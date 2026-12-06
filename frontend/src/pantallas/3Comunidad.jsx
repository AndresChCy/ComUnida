import { useState } from 'react';
import {
  ArrowLeft,
  Plus,
  ChevronRight,
  ShoppingBag,
  Package,
  MapPin,
  Calendar,
  CheckCircle2,
  Info,
  UserRound,
  UserPlus,
} from 'lucide-react';
import { incorporarMiembro, listarMiembros, obtenerComunidad } from '../api/comunidades';
import { listarPedidosConParticipantes } from '../api/pedidos';
import {
  Aviso,
  Avatar,
  BarraProgreso,
  CajaError,
  Cargando,
  PanelIcono,
  PortadaComunidad,
  clasesCampo,
} from '../componentes/ui';
import { useCarga } from '../hooks/useCarga';
import { useUsuario } from '../usuarios/UsuarioContext';
import {
  USUARIOS_DEMO,
  esUuid,
  inicialesDeUsuario,
  nombreDeUsuario,
} from '../usuarios/usuariosDemo';
import {
  ESTADOS_MEMBRESIA,
  ROLES,
  calcularAvance,
  cantidadConUnidad,
  etiquetaEstado,
  fechaCorta,
  mesYAnio,
  numero,
  ordenarPedidos,
  pedidoAbierto,
  plural,
} from '../utils/formato';

const PESTANAS = [
  { id: 'compras', etiqueta: 'Compras al por mayor' },
  { id: 'miembros', etiqueta: 'Miembros' },
  { id: 'info', etiqueta: 'Info' },
];

function TextoCierre({ pedido }) {
  if (!pedido.closing_at) return 'Sin fecha de cierre';

  return `${pedidoAbierto(pedido) ? 'Hasta el' : 'Cerró el'} ${fechaCorta(pedido.closing_at)}`;
}

function CompraDestacada({ item, onVerCompra }) {
  const { pedido, participantes } = item;
  const avance = calcularAvance(pedido, participantes);
  const estado = etiquetaEstado(pedido);
  const abierto = pedidoAbierto(pedido);

  return (
    <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm overflow-hidden flex flex-col md:flex-row">
      <PanelIcono className="w-full h-44 md:h-auto md:w-2/5" />

      <div className="p-5 md:p-6 space-y-4 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className={`text-xs font-bold px-3 py-1 rounded-full ${estado.estilo}`}>
            {abierto
              ? avance.metaAlcanzada
                ? 'Meta alcanzada'
                : `Faltan ${cantidadConUnidad(avance.restante, pedido.unit)}`
              : estado.etiqueta}
          </span>
          <span className="text-xs text-stone-500 flex items-center gap-1">
            <Calendar className="w-3.5 h-3.5" /> <TextoCierre pedido={pedido} />
          </span>
        </div>

        <div className="space-y-1">
          <h3 className="font-serif font-bold text-2xl text-stone-900">{pedido.title}</h3>
          <p className="text-xs text-stone-500">
            {avance.participantesActivos}{' '}
            {plural(avance.participantesActivos, 'participante', 'participantes')}
          </p>
        </div>

        <div className="space-y-2">
          <div className="flex items-end justify-between">
            <p className="text-stone-500 text-sm">
              <span className="font-serif font-bold text-2xl text-stone-900">
                {numero(avance.comprometido)}
              </span>{' '}
              / {cantidadConUnidad(avance.meta, pedido.unit)}
            </p>
            <span className="text-sm font-bold text-[#2D5A43]">{avance.porcentaje} %</span>
          </div>
          <BarraProgreso porcentaje={avance.porcentaje} />
        </div>

        <button
          type="button"
          onClick={() => onVerCompra(pedido)}
          className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
        >
          <ShoppingBag className="w-4 h-4" />
          {abierto ? 'Ver compra y participar' : 'Ver compra'}
        </button>
      </div>
    </div>
  );
}

function CompraCompacta({ item, onVerCompra }) {
  const { pedido, participantes } = item;
  const avance = calcularAvance(pedido, participantes);
  const estado = etiquetaEstado(pedido);

  return (
    <button
      type="button"
      onClick={() => onVerCompra(pedido)}
      className="w-full bg-white rounded-2xl border border-stone-200/80 shadow-sm p-4 flex items-center gap-4 text-left hover:border-[#2D5A43]/40 transition-colors cursor-pointer"
    >
      <div className="w-10 h-10 rounded-xl bg-[#E1EFE6] text-[#2D5A43] flex items-center justify-center shrink-0">
        <Package className="w-5 h-5" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="font-semibold text-sm text-stone-900 flex items-center gap-2">
          <span className="truncate">{pedido.title}</span>
          {!pedidoAbierto(pedido) && (
            <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full shrink-0 ${estado.estilo}`}>
              {estado.etiqueta}
            </span>
          )}
        </p>
        <p className="text-xs text-stone-500 truncate">
          {numero(avance.comprometido)} / {cantidadConUnidad(avance.meta, pedido.unit)} ·{' '}
          {avance.porcentaje} % · <TextoCierre pedido={pedido} />
        </p>
      </div>
      <ChevronRight className="w-5 h-5 text-stone-400 shrink-0" />
    </button>
  );
}

function PestanaCompras({ items, puedeCrear, onVerCompra, onCrearCompra }) {
  const ordenados = [...items].sort((a, b) => ordenarPedidos(a.pedido, b.pedido));
  const abiertos = ordenados.filter(({ pedido }) => pedidoAbierto(pedido));
  const historial = ordenados.filter(({ pedido }) => !pedidoAbierto(pedido));
  const [destacada, ...resto] = abiertos;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-serif font-bold text-xl text-stone-900">Compras al por mayor</h2>
        <span className="text-xs font-bold text-[#2D5A43]">{abiertos.length} abiertas</span>
      </div>

      {destacada ? (
        <>
          <CompraDestacada item={destacada} onVerCompra={onVerCompra} />
          {resto.map((item) => (
            <CompraCompacta key={item.pedido.id} item={item} onVerCompra={onVerCompra} />
          ))}
        </>
      ) : (
        <p className="text-sm text-stone-500 bg-white rounded-2xl border border-stone-200/80 p-6 text-center">
          Esta comunidad aún no tiene compras abiertas.
          {puedeCrear && ' ¡Crea la primera!'}
        </p>
      )}

      <button
        type="button"
        onClick={onCrearCompra}
        disabled={!puedeCrear}
        title={puedeCrear ? undefined : 'Solo los miembros pueden crear pedidos'}
        className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
      >
        <Plus className="w-4 h-4" /> Crear una compra colectiva
      </button>

      {historial.length > 0 && (
        <div className="space-y-3 pt-4">
          <h3 className="font-serif font-bold text-base text-stone-700">Historial</h3>
          {historial.map((item) => (
            <CompraCompacta key={item.pedido.id} item={item} onVerCompra={onVerCompra} />
          ))}
        </div>
      )}
    </div>
  );
}

function FormularioIncorporar({ comunidadId, miembros, onIncorporado }) {
  const usuario = useUsuario();
  const idsActuales = new Set(miembros.map((miembro) => miembro.user_id));
  const candidatos = USUARIOS_DEMO.filter((demo) => !idsActuales.has(demo.id));

  const OTRO = '__otro__';
  const [seleccion, setSeleccion] = useState(candidatos[0]?.id ?? OTRO);
  const [otroId, setOtroId] = useState('');
  const [rol, setRol] = useState('MEMBER');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);

  const idElegido = seleccion === OTRO ? otroId.trim().toLowerCase() : seleccion;
  const valido = esUuid(idElegido) && !idsActuales.has(idElegido);

  const enviar = async (evento) => {
    evento.preventDefault();
    if (!valido || enviando) return;

    setEnviando(true);
    setError(null);

    try {
      await incorporarMiembro(comunidadId, {
        usuarioId: idElegido,
        actuaPor: usuario.id,
        rol,
      });
      setOtroId('');
      setSeleccion(candidatos.find((demo) => demo.id !== idElegido)?.id ?? OTRO);
      onIncorporado();
    } catch (e) {
      setError(e);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <form
      onSubmit={enviar}
      className="bg-white rounded-2xl border border-stone-200/80 shadow-sm p-5 space-y-3"
    >
      <h3 className="font-serif font-bold text-base text-stone-900 flex items-center gap-2">
        <UserPlus className="w-4 h-4 text-[#2D5A43]" /> Incorporar miembro
      </h3>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
        <select
          aria-label="Usuario a incorporar"
          value={seleccion}
          onChange={(e) => setSeleccion(e.target.value)}
          className={`${clasesCampo} sm:col-span-2`}
        >
          {candidatos.map((demo) => (
            <option key={demo.id} value={demo.id}>
              {demo.nombre}
            </option>
          ))}
          <option value={OTRO}>Otro usuario (UUID)...</option>
        </select>

        <select
          aria-label="Rol"
          value={rol}
          onChange={(e) => setRol(e.target.value)}
          className={clasesCampo}
        >
          <option value="MEMBER">Miembro</option>
          <option value="ADMIN">Administrador</option>
        </select>
      </div>

      {seleccion === OTRO && (
        <input
          type="text"
          value={otroId}
          onChange={(e) => setOtroId(e.target.value)}
          placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
          aria-label="UUID del usuario"
          spellCheck={false}
          className={`${clasesCampo} font-mono text-xs`}
        />
      )}

      <CajaError error={error} />

      <button
        type="submit"
        disabled={!valido || enviando}
        className="w-full sm:w-auto bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-xs font-semibold px-5 py-3 rounded-xl transition-colors cursor-pointer"
      >
        {enviando ? 'Incorporando...' : 'Incorporar a la comunidad'}
      </button>
    </form>
  );
}

function PestanaMiembros({ comunidadId, miembros, esAdmin, onIncorporado }) {
  const usuario = useUsuario();
  const activos = miembros.filter((miembro) => miembro.status === 'ACTIVE');

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-serif font-bold text-xl text-stone-900">Miembros</h2>
        <span className="text-xs font-bold text-[#2D5A43]">{activos.length} en total</span>
      </div>

      <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm divide-y divide-stone-100">
        {miembros.map((miembro) => (
          <div key={miembro.id} className="flex items-center gap-3 p-4">
            <Avatar iniciales={inicialesDeUsuario(miembro.user_id)} className="w-9 h-9 text-xs" />
            <p className="flex-1 text-sm font-semibold text-stone-800">
              {nombreDeUsuario(miembro.user_id)}
              {miembro.user_id === usuario.id && (
                <span className="ml-2 text-[10px] font-bold text-[#2D5A43] bg-[#E1EFE6] px-2 py-0.5 rounded-full">
                  Tú
                </span>
              )}
            </p>
            <span className="text-xs text-stone-500">
              {ROLES[miembro.role]}
              {miembro.status !== 'ACTIVE' && ` · ${ESTADOS_MEMBRESIA[miembro.status]}`}
            </span>
          </div>
        ))}
      </div>

      {esAdmin ? (
        <FormularioIncorporar
          comunidadId={comunidadId}
          miembros={miembros}
          onIncorporado={onIncorporado}
        />
      ) : (
        <Aviso>Solo los administradores de la comunidad pueden incorporar nuevos miembros.</Aviso>
      )}
    </div>
  );
}

function PestanaInfo({ comunidad }) {
  const filas = [
    { icono: MapPin, etiqueta: 'Ubicación', valor: comunidad.location },
    { icono: Calendar, etiqueta: 'Creada', valor: mesYAnio(comunidad.created_at) },
    ...(comunidad.created_by
      ? [{ icono: UserRound, etiqueta: 'Creada por', valor: nombreDeUsuario(comunidad.created_by) }]
      : []),
  ];

  return (
    <div className="space-y-4">
      <h2 className="font-serif font-bold text-xl text-stone-900">Información</h2>
      <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm p-5 space-y-4">
        <p className="text-sm text-stone-600 leading-relaxed">
          {comunidad.description || 'Esta comunidad no tiene descripción.'}
        </p>
        <dl className="space-y-3">
          {filas.map(({ icono: Icono, etiqueta, valor }) => (
            <div key={etiqueta} className="flex items-start gap-3 text-sm">
              <Icono className="w-4 h-4 text-[#2D5A43] mt-0.5 shrink-0" />
              <dt className="text-stone-500 w-32 shrink-0">{etiqueta}</dt>
              <dd className="text-stone-800 font-medium">{valor}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="text-xs text-stone-400 flex items-center gap-1">
        <Info className="w-3.5 h-3.5" /> ID: <span className="font-mono">{comunidad.id}</span>
      </p>
    </div>
  );
}

export default function Comunidad({
  comunidad: comunidadRecibida,
  onVolver,
  onVerCompra,
  onCrearCompra,
}) {
  const usuario = useUsuario();
  const [pestanaActiva, setPestanaActiva] = useState('compras');
  const id = comunidadRecibida.id;

  const detalle = useCarga(() => obtenerComunidad(id), [id]);
  const miembros = useCarga(() => listarMiembros(id), [id]);
  const pedidos = useCarga(() => listarPedidosConParticipantes(id), [id]);

  // La que llegó desde Descubrir sirve mientras se carga la versión actualizada.
  const comunidad = detalle.datos ?? comunidadRecibida;

  const listaMiembros = miembros.datos ?? [];
  const miembrosActivos = listaMiembros.filter((miembro) => miembro.status === 'ACTIVE');
  const miMembresia = miembrosActivos.find((miembro) => miembro.user_id === usuario.id);
  const esMiembro = Boolean(miMembresia);
  const esAdmin = miMembresia?.role === 'ADMIN';

  const items = pedidos.datos ?? [];
  const abiertos = items.filter(({ pedido }) => pedidoAbierto(pedido)).length;

  return (
    <div className="space-y-6">
      {/* Encabezado con botón volver */}
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-white border border-stone-200 hover:bg-stone-100 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <span className="text-xs tracking-wider uppercase font-bold text-stone-500">
          Volver a comunidades
        </span>
      </div>

      {detalle.error && <CajaError error={detalle.error} onReintentar={detalle.recargar} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Columna izquierda: presentación de la comunidad */}
        <div className="space-y-5 lg:col-span-1">
          <PortadaComunidad comunidad={comunidad} className="w-full h-48 sm:h-56 rounded-3xl shadow-sm" />

          <div className="space-y-2">
            <span className="text-xs tracking-wider uppercase font-bold text-[#C0603A] flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5" /> {comunidad.location}
            </span>
            <h1 className="font-serif text-3xl sm:text-4xl font-bold leading-tight text-stone-900">
              {comunidad.name}
            </h1>
            {comunidad.description && (
              <p className="text-sm text-stone-600 leading-relaxed">{comunidad.description}</p>
            )}
          </div>

          {/* Estadísticas y estado de membresía */}
          <div className="bg-[#E1EFE6] rounded-2xl p-5 space-y-4">
            <div className="flex gap-8">
              <div>
                <p className="font-serif font-bold text-3xl text-[#2D5A43]">
                  {miembros.datos ? miembrosActivos.length : '–'}
                </p>
                <p className="text-xs text-stone-600">miembros</p>
              </div>
              <div>
                <p className="font-serif font-bold text-3xl text-[#2D5A43]">
                  {pedidos.datos ? abiertos : '–'}
                </p>
                <p className="text-xs text-stone-600">compras abiertas</p>
              </div>
            </div>

            {miembros.datos &&
              (esMiembro ? (
                <span className="text-xs font-bold text-[#2D5A43] flex items-center gap-1">
                  <CheckCircle2 className="w-4 h-4" />
                  {esAdmin ? 'Eres administrador' : 'Ya eres miembro'}
                </span>
              ) : (
                <p className="text-xs text-stone-600 leading-relaxed">
                  Aún no eres miembro de esta comunidad. Pídele a un administrador que te
                  incorpore para poder participar en sus pedidos.
                </p>
              ))}
          </div>
        </div>

        {/* Columna derecha: pestañas y contenido */}
        <div className="space-y-5 lg:col-span-2">
          <div className="flex gap-6 border-b border-stone-200 overflow-x-auto">
            {PESTANAS.map((pestana) => (
              <button
                key={pestana.id}
                type="button"
                onClick={() => setPestanaActiva(pestana.id)}
                className={`pb-3 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors cursor-pointer ${
                  pestanaActiva === pestana.id
                    ? 'border-[#2D5A43] text-[#2D5A43] font-bold'
                    : 'border-transparent text-stone-500 hover:text-stone-700'
                }`}
              >
                {pestana.etiqueta}
              </button>
            ))}
          </div>

          {pestanaActiva === 'compras' &&
            (pedidos.error ? (
              <CajaError error={pedidos.error} onReintentar={pedidos.recargar} />
            ) : pedidos.datos === null ? (
              <Cargando texto="Cargando compras..." />
            ) : (
              <PestanaCompras
                items={items}
                puedeCrear={esMiembro}
                onVerCompra={onVerCompra}
                onCrearCompra={onCrearCompra}
              />
            ))}

          {pestanaActiva === 'miembros' &&
            (miembros.error ? (
              <CajaError error={miembros.error} onReintentar={miembros.recargar} />
            ) : miembros.datos === null ? (
              <Cargando texto="Cargando miembros..." />
            ) : (
              <PestanaMiembros
                comunidadId={id}
                miembros={listaMiembros}
                esAdmin={esAdmin}
                onIncorporado={miembros.recargar}
              />
            ))}

          {pestanaActiva === 'info' && <PestanaInfo comunidad={comunidad} />}
        </div>
      </div>
    </div>
  );
}
