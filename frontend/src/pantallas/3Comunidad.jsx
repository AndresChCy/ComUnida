import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Plus, ChevronRight, ShoppingBag, Package, MapPin, Calendar, CheckCircle2, Info, Lock, UserPlus } from 'lucide-react';
import { apiGet, apiPost } from '../api';
import { getCurrentUserId } from '../sesion';
import { formatCLP, formatFecha, etiquetaEstadoPedido, nombreProducto } from '../precios';
import { imagenProducto } from '../imagenes';

const PESTANAS = [
  { id: 'compras', etiqueta: 'Compras al por mayor' },
  { id: 'miembros', etiqueta: 'Miembros' },
  { id: 'info', etiqueta: 'Info' },
];

const corto = (id = '') => id.slice(0, 8);
const iniciales = (id = '') => id.replaceAll('-', '').slice(0, 2).toUpperCase() || 'U';

function ImagenConRespaldo({ src, alt, className }) {
  const [fallo, setFallo] = useState(false);
  if (!src || fallo) {
    return (
      <div className={`${className} bg-[#E1E2FA] flex items-center justify-center`}>
        <Package className="w-10 h-10 text-[#535BE0]/50" />
      </div>
    );
  }
  return <img src={src} alt={alt} onError={() => setFallo(true)} className={`${className} object-cover`} />;
}

function CompraCard({ pedido, onVerPedido, compacta = false }) {
  const items = pedido.items || [];
  const resumen = items.length ? items.map((item) => nombreProducto(item)).join(', ') : `${Number(pedido.goal_amount || 0)} ${pedido.unit || ''}`;
  const nombre = pedido.title || 'Pedido comunitario';
  const estado = etiquetaEstadoPedido(pedido.status);

  if (compacta) {
    return (
      <button type="button" onClick={() => onVerPedido(pedido)} className="w-full bg-white rounded-2xl border border-stone-200/80 shadow-sm p-4 flex items-center gap-4 text-left hover:border-[#535BE0]/40 transition-colors cursor-pointer">
        <div className="w-10 h-10 rounded-xl bg-[#E1E2FA] text-[#535BE0] flex items-center justify-center shrink-0"><Package className="w-5 h-5" /></div>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-sm text-stone-900">{nombre}</p>
          <p className="text-xs text-stone-500 truncate">{resumen} · {estado}</p>
        </div>
        <ChevronRight className="w-5 h-5 text-stone-400 shrink-0" />
      </button>
    );
  }

  const cierre = formatFecha(pedido.closing_at);
  return (
    <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm overflow-hidden flex flex-col md:flex-row">
      <ImagenConRespaldo src={imagenProducto(items[0]?.product_name)} alt={nombre} className="w-full h-44 md:h-auto md:w-2/5" />
      <div className="p-5 md:p-6 space-y-4 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs bg-[#E1E2FA] text-[#535BE0] font-bold px-3 py-1 rounded-full">{estado}</span>
          {cierre && <span className="text-xs text-stone-500 flex items-center gap-1"><Calendar className="w-3.5 h-3.5" />Hasta {cierre}</span>}
        </div>
        <div className="space-y-1">
          <h3 className="font-serif font-bold text-2xl text-stone-900">{nombre}</h3>
          <p className="text-xs text-stone-500">{resumen}</p>
          <p className="text-xs text-stone-600">{pedido.description || 'Compra colectiva de la comunidad.'}</p>
        </div>
        {items.length > 0 && (
          <div className="space-y-2">
            {items.map((item) => (
              <div key={item.product_id} className="text-xs text-stone-600 flex justify-between gap-3">
                <span>{nombreProducto(item)}</span>
                <strong className="text-stone-800">
                  {item.unit_price != null ? `${formatCLP(item.unit_price)} por unidad · ` : ''}Meta: {Number(item.goal_amount)} uds.
                </strong>
              </div>
            ))}
          </div>
        )}
        <button type="button" onClick={() => onVerPedido(pedido)} className="w-full bg-[#535BE0] hover:bg-[#191F8A] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer">
          <ShoppingBag className="w-4 h-4" />Ver compra y participar
        </button>
      </div>
    </div>
  );
}

export default function Comunidad({ comunidad, onVolver, onCrearPedido, onVerPedido }) {
  const currentUserId = getCurrentUserId();
  const [miembros, setMiembros] = useState([]);
  const [pedidos, setPedidos] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [recarga, setRecarga] = useState(0);
  const [pestanaActiva, setPestanaActiva] = useState('compras');

  const [invitando, setInvitando] = useState(false);
  const [nuevoMiembro, setNuevoMiembro] = useState('');
  const [errorInvitacion, setErrorInvitacion] = useState('');
  const [avisoInvitacion, setAvisoInvitacion] = useState('');
  const [guardandoInvitacion, setGuardandoInvitacion] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([apiGet(`/communities/${comunidad.id}/members`), apiGet(`/communities/${comunidad.id}/orders`)])
      .then(([m, o]) => {
        if (!active) return;
        setMiembros(m);
        setPedidos(o);
        setError('');
      })
      .catch((e) => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [comunidad.id, recarga]);

  // La API lista las membresías en cualquier estado; solo las no removidas son relevantes para la persona.
  const vigentes = useMemo(() => miembros.filter((m) => m.status !== 'REMOVED'), [miembros]);
  const activos = useMemo(() => miembros.filter((m) => m.status === 'ACTIVE'), [miembros]);
  const miMembresia = activos.find((m) => m.user_id === currentUserId);
  const esMiembro = !!miMembresia;
  const esAdmin = miMembresia?.role === 'ADMIN';

  // Abiertos primero y, dentro de cada grupo, los más nuevos arriba.
  const pedidosOrdenados = useMemo(
    () => [...pedidos].sort((a, b) => (a.status === 'OPEN' ? 0 : 1) - (b.status === 'OPEN' ? 0 : 1) || String(b.created_at).localeCompare(String(a.created_at))),
    [pedidos],
  );

  const nombre = comunidad.name || 'Comunidad';
  const ubicacion = comunidad.location;
  const descripcion = comunidad.description || 'Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.';

  async function agregarMiembro(e) {
    e.preventDefault();
    setErrorInvitacion('');
    setAvisoInvitacion('');
    const userId = nuevoMiembro.trim();
    if (!userId) {
      setErrorInvitacion('Pega el ID de usuario de tu vecino.');
      return;
    }
    setGuardandoInvitacion(true);
    try {
      // Solo un ADMIN activo de la comunidad puede incorporar gente; quien invita sale del token.
      await apiPost(`/communities/${comunidad.id}/members`, { user_id: userId, role: 'MEMBER' });
      setNuevoMiembro('');
      setAvisoInvitacion('Vecino incorporado a la comunidad.');
      setRecarga((n) => n + 1);
    } catch (err) {
      setErrorInvitacion(err.status === 404 ? 'No existe un usuario activo con ese ID.' : err.status === 409 ? 'Esa persona ya es miembro de la comunidad.' : err.message);
    } finally {
      setGuardandoInvitacion(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-white border border-stone-200 hover:bg-stone-100 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5" /></button>
          <span className="text-xs tracking-wider uppercase font-bold text-stone-500">Volver a mis comunidades</span>
        </div>
        {esAdmin && (
          <button type="button" onClick={() => setInvitando((prev) => !prev)} className="bg-white hover:bg-stone-50 border border-stone-200 text-stone-700 text-xs font-semibold px-3.5 py-2 rounded-xl flex items-center gap-2 shadow-sm transition-colors cursor-pointer">
            <UserPlus className="w-4 h-4 text-[#535BE0]" />
            <span>Invitar vecinos</span>
          </button>
        )}
      </div>

      {esAdmin && invitando && (
        <form onSubmit={agregarMiembro} className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/80 shadow-sm space-y-3">
          <div className="space-y-0.5">
            <span className="text-[11px] font-bold uppercase text-stone-400 block">Incorporar un vecino</span>
            <p className="text-xs text-stone-500">Pídele su ID de usuario (aparece en su pantalla de inicio) y pégalo aquí. Solo los administradores pueden incorporar miembros.</p>
          </div>
          <div className="flex flex-col sm:flex-row gap-3">
            <input
              value={nuevoMiembro}
              onChange={(e) => setNuevoMiembro(e.target.value)}
              placeholder="ID de usuario (UUID)"
              aria-label="ID de usuario del vecino"
              className="flex-1 bg-stone-50 border border-stone-200 rounded-xl py-3 px-4 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
            />
            <button disabled={guardandoInvitacion} className="bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white text-xs font-semibold px-6 py-3 rounded-full cursor-pointer whitespace-nowrap">
              {guardandoInvitacion ? 'Agregando…' : 'Agregar a la comunidad'}
            </button>
          </div>
          {errorInvitacion && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{errorInvitacion}</p>}
          {avisoInvitacion && <p className="text-sm text-green-800 bg-green-50 border border-green-200 rounded-xl p-3">{avisoInvitacion}</p>}
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-5 lg:col-span-1">
          <ImagenConRespaldo src={null} alt={nombre} className="w-full h-48 sm:h-56 rounded-3xl shadow-sm" />
          <div className="space-y-2">
            <span className="text-xs tracking-wider uppercase font-bold text-[#643AC0] flex items-center gap-1"><MapPin className="w-3.5 h-3.5" />{ubicacion}</span>
            <h1 className="font-serif text-3xl sm:text-4xl font-bold leading-tight text-stone-900">{nombre}</h1>
            <p className="text-sm text-stone-600 leading-relaxed">{descripcion}</p>
          </div>
          <div className="bg-[#E1E2FA] rounded-2xl p-5 flex items-center justify-between gap-4">
            <div className="flex gap-8">
              <div><p className="font-serif font-bold text-3xl text-[#535BE0]">{activos.length}</p><p className="text-xs text-stone-600">miembros</p></div>
              <div><p className="font-serif font-bold text-3xl text-[#535BE0]">{pedidos.length}</p><p className="text-xs text-stone-600">compras al por mayor</p></div>
            </div>
            {esMiembro
              ? <span className="text-xs font-bold text-[#535BE0] flex items-center gap-1 whitespace-nowrap"><CheckCircle2 className="w-4 h-4" />{esAdmin ? 'Administrador' : 'Miembro activo'}</span>
              : <span className="text-xs font-semibold text-[#535BE0] flex items-center gap-1 whitespace-nowrap"><Lock className="w-3.5 h-3.5" />Comunidad privada</span>}
          </div>
        </div>

        <div className="space-y-5 lg:col-span-2">
          <div className="flex gap-6 border-b border-stone-200 overflow-x-auto">
            {PESTANAS.map((pestana) => (
              <button key={pestana.id} type="button" onClick={() => setPestanaActiva(pestana.id)} className={`pb-3 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors cursor-pointer ${pestanaActiva === pestana.id ? 'border-[#535BE0] text-[#535BE0] font-bold' : 'border-transparent text-stone-500 hover:text-stone-700'}`}>{pestana.etiqueta}</button>
            ))}
          </div>

          {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

          {pestanaActiva === 'compras' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Compras</h2><span className="text-xs font-bold text-[#535BE0]">{pedidos.length} pedidos</span></div>
              {loading ? (
                <p className="text-sm text-stone-500 bg-white rounded-2xl p-6">Cargando pedidos…</p>
              ) : pedidosOrdenados.length ? (
                <>
                  <CompraCard pedido={pedidosOrdenados[0]} onVerPedido={onVerPedido} />
                  {pedidosOrdenados.slice(1).map((pedido) => <CompraCard key={pedido.id} pedido={pedido} onVerPedido={onVerPedido} compacta />)}
                </>
              ) : (
                <p className="text-sm text-stone-500 bg-white rounded-2xl border border-stone-200/80 p-6 text-center">Esta comunidad aún no tiene compras. ¡Crea la primera!</p>
              )}
              {esMiembro ? (
                <button type="button" onClick={onCrearPedido} className="w-full bg-[#535BE0] hover:bg-[#191F8A] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"><Plus className="w-4 h-4" />Crear una compra colectiva</button>
              ) : (
                !loading && <p className="text-xs text-stone-500 text-center">Solo los miembros activos pueden crear compras y participar en ellas.</p>
              )}
            </div>
          )}

          {pestanaActiva === 'miembros' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Miembros</h2><span className="text-xs font-bold text-[#535BE0]">{vigentes.length} en total</span></div>
              <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm divide-y divide-stone-100">
                {loading ? <p className="p-4 text-sm text-stone-500">Cargando miembros…</p> : vigentes.map((miembro) => (
                  <div key={miembro.id} className="flex items-center gap-3 p-4">
                    <div className="w-9 h-9 rounded-full bg-[#E1E2FA] text-[#535BE0] font-bold text-xs flex items-center justify-center border border-[#535BE0]/20">{iniciales(miembro.user_id)}</div>
                    <p className="flex-1 text-sm font-semibold text-stone-800">{miembro.user_id === currentUserId ? 'Tú (Sesión actual)' : `Vecino ${corto(miembro.user_id)}`}</p>
                    {miembro.status === 'PENDING' && <span className="text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200 rounded-full px-2 py-0.5">Pendiente</span>}
                    <span className="text-xs text-stone-500">{miembro.role === 'ADMIN' ? 'Administrador' : 'Miembro'}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {pestanaActiva === 'info' && (
            <div className="space-y-4">
              <h2 className="font-serif font-bold text-xl text-stone-900">Información</h2>
              <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm p-5 space-y-4">
                <p className="text-sm text-stone-600 leading-relaxed">{descripcion}</p>
                <dl className="space-y-3">
                  <div className="flex items-start gap-3 text-sm"><MapPin className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0" /><dt className="text-stone-500 w-32 shrink-0">Dirección</dt><dd className="text-stone-800 font-medium">{ubicacion}</dd></div>
                  <div className="flex items-start gap-3 text-sm"><Lock className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0" /><dt className="text-stone-500 w-32 shrink-0">Privacidad</dt><dd className="text-stone-800 font-medium">Solo participan miembros que incorpora un administrador</dd></div>
                  <div className="flex items-start gap-3 text-sm"><Info className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0" /><dt className="text-stone-500 w-32 shrink-0">Administración</dt><dd className="text-stone-800 font-medium">{activos.filter((m) => m.role === 'ADMIN').length || '—'} administrador(es)</dd></div>
                  <div className="flex items-start gap-3 text-sm"><Calendar className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0" /><dt className="text-stone-500 w-32 shrink-0">Creada</dt><dd className="text-stone-800 font-medium">{formatFecha(comunidad.created_at) || 'No disponible'}</dd></div>
                </dl>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
