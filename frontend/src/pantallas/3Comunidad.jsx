import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Plus, ChevronRight, ShoppingBag, Package, MapPin, Calendar, CheckCircle2, Info, QrCode, Copy, Check, Lock } from 'lucide-react';
import { apiGet } from '../api';
import { getCurrentUserId } from '../sesion';
import { formatCLP, nombreProducto } from '../precios';

const PESTANAS = [
  { id: 'compras', etiqueta: 'Compras al por mayor' },
  { id: 'miembros', etiqueta: 'Miembros' },
  { id: 'info', etiqueta: 'Info' },
];
const IMAGEN_COMUNIDAD = 'https://thumb.wikimedia.org/wikipedia/commons/thumb/3/3e/Edificio_Pedro_de_Valdivia%2C_Concepci%C3%B3n.jpg/500px-Edificio_Pedro_de_Valdivia%2C_Concepci%C3%B3n.jpg?utm_source=es.wikipedia.org&utm_campaign=index&utm_content=thumbnail';
const IMAGEN_COMPRA = 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=1200&q=80';
const initials = (value = '') => value.replaceAll('-', '').slice(0, 2).toUpperCase() || 'U';

function ImagenConRespaldo({ src, alt, className, fallback = IMAGEN_COMUNIDAD }) {
  const [fallo, setFallo] = useState(!src);
  if (fallo) return <div className={`${className} bg-[#E1EFE6] flex items-center justify-center`}><Package className="w-10 h-10 text-[#535BE0]/50"/></div>;
  return <img src={src || fallback} alt={alt} onError={() => setFallo(true)} className={`${className} object-cover`}/>;
}

function CompraCard({ pedido, onVerPedido, compacta = false }) {
  const items = pedido.items || [];
  const resumen = items.length ? items.map((item) => nombreProducto(item)).join(', ') : `${pedido.goal_amount || 0} ${pedido.unit || ''}`;
  const nombre = pedido.title || 'Pedido comunitario';
  if (compacta) return (
    <button type="button" onClick={() => onVerPedido(pedido)} className="w-full bg-white rounded-2xl border border-stone-200/80 shadow-sm p-4 flex items-center gap-4 text-left hover:border-[#535BE0]/40 transition-colors cursor-pointer">
      <div className="w-10 h-10 rounded-xl bg-[#E1EFE6] text-[#535BE0] flex items-center justify-center shrink-0"><Package className="w-5 h-5"/></div>
      <div className="flex-1 min-w-0"><p className="font-semibold text-sm text-stone-900">{nombre}</p><p className="text-xs text-stone-500 truncate">{resumen} · {pedido.status || 'OPEN'}</p></div><ChevronRight className="w-5 h-5 text-stone-400 shrink-0"/>
    </button>
  );
  return (
    <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm overflow-hidden flex flex-col md:flex-row">
      <ImagenConRespaldo src={pedido.image_url || pedido.items?.[0]?.image_url || pedido.imagen || IMAGEN_COMPRA} alt={nombre} className="w-full h-44 md:h-auto md:w-2/5" fallback={IMAGEN_COMPRA}/>
      <div className="p-5 md:p-6 space-y-4 flex-1">
        <div className="flex items-center justify-between gap-2"><span className="text-xs bg-[#E1EFE6] text-[#535BE0] font-bold px-3 py-1 rounded-full">{pedido.status === 'OPEN' ? 'Abierto' : pedido.status || 'Pedido'}</span>{pedido.closing_at && <span className="text-xs text-stone-500 flex items-center gap-1"><Calendar className="w-3.5 h-3.5"/>Hasta {new Date(pedido.closing_at).toLocaleDateString('es-CL')}</span>}</div>
        <div className="space-y-1"><h3 className="font-serif font-bold text-2xl text-stone-900">{nombre}</h3><p className="text-xs text-stone-500">{resumen}</p><p className="text-xs text-stone-600">{pedido.description || 'Compra colectiva de la comunidad.'}</p></div>
        {items.length > 0 && <div className="space-y-2">{items.map((item) => <div key={item.product_id} className="text-xs text-stone-600 flex justify-between gap-3"><span>{nombreProducto(item)}</span><strong className="text-stone-800">{item.unit_price != null ? `${formatCLP(item.unit_price)} por unidad · ` : ''}Meta: {Number(item.goal_amount)} {item.unit}</strong></div>)}</div>}
        <button type="button" onClick={() => onVerPedido(pedido)} className="w-full bg-[#535BE0] hover:bg-[#234734] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"><ShoppingBag className="w-4 h-4"/>Ver compra y participar</button>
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
  const [pestanaActiva, setPestanaActiva] = useState('compras');
  const [mostrarQR, setMostrarQR] = useState(false);
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([apiGet(`/communities/${comunidad.id}/members`), apiGet(`/communities/${comunidad.id}/orders`)]).then(([m, o]) => {
      if (active) { setMiembros(m); setPedidos(o); }
    }).catch((e) => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [comunidad.id]);

  const esMiembro = useMemo(() => miembros.some((m) => m.user_id === currentUserId && m.status === 'ACTIVE'), [miembros, currentUserId]);
  const nombre = comunidad.name || 'Comunidad';
  const ubicacion = comunidad.location || 'Concepción';
  const descripcion = comunidad.description || 'Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.';
  const codigoInvitacion = comunidad.invite_code || comunidad.id.slice(0, 8).toUpperCase();

  function copiarCodigo() {
    navigator.clipboard?.writeText(codigoInvitacion);
    setCopiado(true);
    setTimeout(() => setCopiado(false), 2000);
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-white border border-stone-200 hover:bg-stone-100 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5"/></button>
          <span className="text-xs tracking-wider uppercase font-bold text-stone-500">Volver a mis comunidades</span>
        </div>
        <button type="button" onClick={() => setMostrarQR((prev) => !prev)} className="bg-white hover:bg-stone-50 border border-stone-200 text-stone-700 text-xs font-semibold px-3.5 py-2 rounded-xl flex items-center gap-2 shadow-sm transition-colors cursor-pointer">
          <QrCode className="w-4 h-4 text-[#535BE0]" />
          <span>Invitar vecinos (Código / QR)</span>
        </button>
      </div>

      {mostrarQR && (
        <div className="bg-white rounded-2xl p-4 sm:p-5 border border-stone-200/80 shadow-sm flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 rounded-xl bg-[#F7F5F0] border border-stone-200 flex items-center justify-center shrink-0">
              <QrCode className="w-11 h-11 text-[#535BE0]" />
            </div>
            <div className="space-y-0.5">
              <span className="text-[11px] font-bold uppercase text-stone-400 block">Código privado de acceso</span>
              <p className="font-mono text-lg font-bold text-[#535BE0] tracking-wider">{codigoInvitacion}</p>
              <p className="text-xs text-stone-500">Compártelo únicamente con residentes de {nombre}.</p>
            </div>
          </div>
          <button type="button" onClick={copiarCodigo} className="w-full sm:w-auto bg-[#E1EFE6] hover:bg-[#d3e7da] text-[#535BE0] text-xs font-bold px-4 py-2.5 rounded-full flex items-center justify-center gap-1.5 transition-colors cursor-pointer">
            {copiado ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
            {copiado ? 'Código copiado' : 'Copiar código'}
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-5 lg:col-span-1">
          <ImagenConRespaldo src={comunidad.image_url || comunidad.imagen || IMAGEN_COMUNIDAD} alt={nombre} className="w-full h-48 sm:h-56 rounded-3xl shadow-sm"/>
          <div className="space-y-2"><span className="text-xs tracking-wider uppercase font-bold text-[#C0603A] flex items-center gap-1"><MapPin className="w-3.5 h-3.5"/>{ubicacion}</span><h1 className="font-serif text-3xl sm:text-4xl font-bold leading-tight text-stone-900">{nombre}</h1><p className="text-sm text-stone-600 leading-relaxed">{descripcion}</p></div>
          <div className="bg-[#E1EFE6] rounded-2xl p-5 flex items-center justify-between gap-4">
            <div className="flex gap-8">
              <div><p className="font-serif font-bold text-3xl text-[#535BE0]">{miembros.length}</p><p className="text-xs text-stone-600">miembros</p></div>
              <div><p className="font-serif font-bold text-3xl text-[#535BE0]">{pedidos.length}</p><p className="text-xs text-stone-600">compras al por mayor</p></div>
            </div>
            {esMiembro
              ? <span className="text-xs font-bold text-[#535BE0] flex items-center gap-1 whitespace-nowrap"><CheckCircle2 className="w-4 h-4"/>Miembro activo</span>
              : <span className="text-xs font-semibold text-[#535BE0] flex items-center gap-1 whitespace-nowrap"><Lock className="w-3.5 h-3.5"/>Comunidad privada</span>}
          </div>
        </div>
        <div className="space-y-5 lg:col-span-2">
          <div className="flex gap-6 border-b border-stone-200 overflow-x-auto">{PESTANAS.map((pestana) => <button key={pestana.id} type="button" onClick={() => setPestanaActiva(pestana.id)} className={`pb-3 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors cursor-pointer ${pestanaActiva === pestana.id ? 'border-[#535BE0] text-[#535BE0] font-bold' : 'border-transparent text-stone-500 hover:text-stone-700'}`}>{pestana.etiqueta}</button>)}</div>
          {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}
          {pestanaActiva === 'compras' && <div className="space-y-4">
            <div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Compras activas</h2><span className="text-xs font-bold text-[#535BE0]">{pedidos.length} pedidos</span></div>
            {loading ? <p className="text-sm text-stone-500 bg-white rounded-2xl p-6">Cargando pedidos…</p> : pedidos.length ? <><CompraCard pedido={pedidos[0]} onVerPedido={onVerPedido}/>{pedidos.slice(1).map((pedido) => <CompraCard key={pedido.id} pedido={pedido} onVerPedido={onVerPedido} compacta/> )}</> : <p className="text-sm text-stone-500 bg-white rounded-2xl border border-stone-200/80 p-6 text-center">Esta comunidad aún no tiene compras activas. ¡Crea la primera!</p>}
            <button type="button" onClick={onCrearPedido} className="w-full bg-[#535BE0] hover:bg-[#234734] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"><Plus className="w-4 h-4"/>Crear una compra colectiva</button>
          </div>}
          {pestanaActiva === 'miembros' && <div className="space-y-4"><div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Miembros</h2><span className="text-xs font-bold text-[#535BE0]">{miembros.length} en total</span></div><div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm divide-y divide-stone-100">{loading ? <p className="p-4 text-sm text-stone-500">Cargando miembros…</p> : miembros.map((miembro) => <div key={miembro.id} className="flex items-center gap-3 p-4"><div className="w-9 h-9 rounded-full bg-[#E1EFE6] text-[#535BE0] font-bold text-xs flex items-center justify-center border border-[#535BE0]/20">{initials(miembro.user_id)}</div><p className="flex-1 text-sm font-semibold text-stone-800">{miembro.user_id === currentUserId ? 'Tú (Sesión actual)' : `Vecino ${initials(miembro.user_id)}`}</p><span className="text-xs text-stone-500">{miembro.role}</span></div>)}</div></div>}
          {pestanaActiva === 'info' && <div className="space-y-4"><h2 className="font-serif font-bold text-xl text-stone-900">Información</h2><div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm p-5 space-y-4"><p className="text-sm text-stone-600 leading-relaxed">{descripcion}</p><dl className="space-y-3"><div className="flex items-start gap-3 text-sm"><MapPin className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0"/><dt className="text-stone-500 w-32 shrink-0">Ubicación</dt><dd className="text-stone-800 font-medium">{ubicacion}</dd></div><div className="flex items-start gap-3 text-sm"><Lock className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0"/><dt className="text-stone-500 w-32 shrink-0">Privacidad</dt><dd className="text-stone-800 font-medium">Cerrada por código / QR</dd></div><div className="flex items-start gap-3 text-sm"><Info className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0"/><dt className="text-stone-500 w-32 shrink-0">Categoría</dt><dd className="text-stone-800 font-medium">{comunidad.category || 'No especificada'}</dd></div><div className="flex items-start gap-3 text-sm"><Calendar className="w-4 h-4 text-[#535BE0] mt-0.5 shrink-0"/><dt className="text-stone-500 w-32 shrink-0">Creada</dt><dd className="text-stone-800 font-medium">{comunidad.created_at ? new Date(comunidad.created_at).toLocaleDateString('es-CL') : 'No disponible'}</dd></div></dl></div></div>}
        </div>
      </div>
    </div>
  );
}