import { useState } from 'react';
import {
  ArrowLeft,
  Users,
  Minus,
  Plus,
  Calendar,
  CheckCircle2,
  ShoppingBag,
  Settings2,
} from 'lucide-react';
import { listarMiembros, obtenerComunidad } from '../api/comunidades';
import {
  cambiarEstadoPedido,
  listarParticipantes,
  obtenerPedido,
  participar,
  retirarse,
} from '../api/pedidos';
import {
  Aviso,
  Avatar,
  BarraProgreso,
  CajaError,
  Cargando,
  PanelIcono,
} from '../componentes/ui';
import { useCarga } from '../hooks/useCarga';
import { useUsuario } from '../usuarios/UsuarioContext';
import { inicialesDeUsuario, nombreDeUsuario } from '../usuarios/usuariosDemo';
import {
  ACCIONES_ESTADO,
  TRANSICIONES,
  UNIDADES,
  calcularAvance,
  cantidadConUnidad,
  etiquetaEstado,
  fechaHora,
  numero,
  pedidoAbierto,
  plural,
} from '../utils/formato';

const FORMATO_CANTIDAD = /^\d{1,9}([.,]\d{1,3})?$/;

// Se trabaja en milésimas para evitar errores de coma flotante (0,1 + 0,2).
const milesimas = (valor) => Math.round(Number(valor) * 1000);

async function cargarDetalle(pedidoId) {
  const pedido = await obtenerPedido(pedidoId);
  const [participantes, miembros, comunidad] = await Promise.all([
    listarParticipantes(pedidoId),
    listarMiembros(pedido.community_id),
    obtenerComunidad(pedido.community_id),
  ]);

  return { pedido, participantes, miembros, comunidad };
}

function SelectorCantidad({ valor, unidad, restante, onCambiar }) {
  const paso = UNIDADES[unidad].paso;
  const texto = valor.trim().replace(',', '.');
  const actual = FORMATO_CANTIDAD.test(valor.trim()) ? Number(texto) : 0;

  const ajustar = (delta) => {
    const siguiente = Math.min(milesimas(actual + delta * paso), milesimas(restante)) / 1000;
    onCambiar(siguiente > 0 ? String(siguiente) : '');
  };

  return (
    <div className="flex items-center gap-1 bg-white border border-stone-200 rounded-xl">
      <button
        type="button"
        onClick={() => ajustar(-1)}
        disabled={actual <= 0}
        className="p-3 text-stone-600 hover:text-[#2D5A43] disabled:text-stone-300 disabled:cursor-not-allowed cursor-pointer"
        title={`Quitar ${paso} ${UNIDADES[unidad].corta}`}
      >
        <Minus className="w-4 h-4" />
      </button>
      <input
        type="text"
        inputMode="decimal"
        value={valor}
        onChange={(e) => onCambiar(e.target.value)}
        placeholder="0"
        aria-label={`Cantidad en ${UNIDADES[unidad].corta}`}
        className="w-20 text-center font-bold text-stone-900 bg-transparent focus:outline-none"
      />
      <button
        type="button"
        onClick={() => ajustar(1)}
        disabled={milesimas(actual) >= milesimas(restante)}
        className="p-3 text-stone-600 hover:text-[#2D5A43] disabled:text-stone-300 disabled:cursor-not-allowed cursor-pointer"
        title={`Agregar ${paso} ${UNIDADES[unidad].corta}`}
      >
        <Plus className="w-4 h-4" />
      </button>
    </div>
  );
}

function ListaParticipantes({ participantes, unidad, usuarioId }) {
  // Primero quienes participan; los que se retiraron quedan como historial.
  const ordenados = [...participantes].sort(
    (a, b) => Number(b.status === 'ACTIVE') - Number(a.status === 'ACTIVE'),
  );

  return (
    <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3">
      <h3 className="font-serif font-bold text-lg text-stone-900">Participantes</h3>

      {ordenados.length === 0 ? (
        <p className="text-xs text-stone-500">Todavía nadie se ha sumado. ¡Sé el primero!</p>
      ) : (
        <div className="divide-y divide-stone-100">
          {ordenados.map((participante) => {
            const activo = participante.status === 'ACTIVE';

            return (
              <div
                key={participante.id}
                className={`flex items-center gap-3 py-3 ${activo ? '' : 'opacity-50'}`}
              >
                <Avatar
                  iniciales={inicialesDeUsuario(participante.user_id)}
                  className="w-8 h-8 text-[11px]"
                />
                <p className="flex-1 text-sm font-semibold text-stone-800">
                  {nombreDeUsuario(participante.user_id)}
                  {participante.user_id === usuarioId && (
                    <span className="ml-2 text-[10px] font-bold text-[#2D5A43] bg-[#E1EFE6] px-2 py-0.5 rounded-full">
                      Tú
                    </span>
                  )}
                </p>
                <span className="text-sm text-stone-700">
                  {activo ? cantidadConUnidad(participante.quantity, unidad) : 'Se retiró'}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function Compra({ compra: compraRecibida, comunidad: comunidadRecibida, onVolver }) {
  const usuario = useUsuario();
  const detalle = useCarga(() => cargarDetalle(compraRecibida.id), [compraRecibida.id]);

  const [cantidad, setCantidad] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);
  const [mensaje, setMensaje] = useState(null);

  if (detalle.error && !detalle.datos) {
    return (
      <div className="space-y-4">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-white border border-stone-200 hover:bg-stone-100 text-stone-700 cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <CajaError error={detalle.error} onReintentar={detalle.recargar} />
      </div>
    );
  }

  if (!detalle.datos) return <Cargando texto="Cargando compra..." />;

  const { pedido, participantes, miembros, comunidad } = detalle.datos;
  const unidad = pedido.unit;
  const abierto = pedidoAbierto(pedido);
  const estado = etiquetaEstado(pedido);
  const avance = calcularAvance(pedido, participantes);

  const miParticipacion = participantes.find((p) => p.user_id === usuario.id);
  const participoActivamente = miParticipacion?.status === 'ACTIVE';
  const miMembresia = miembros.find((m) => m.user_id === usuario.id && m.status === 'ACTIVE');
  const esMiembro = Boolean(miMembresia);
  const puedeGestionar = pedido.created_by === usuario.id || miMembresia?.role === 'ADMIN';
  const transiciones = TRANSICIONES[pedido.status];

  const cantidadTexto = cantidad.trim();
  const cantidadNumero = Number(cantidadTexto.replace(',', '.'));
  const formatoValido = FORMATO_CANTIDAD.test(cantidadTexto) && cantidadNumero > 0;
  const excedeMeta = formatoValido && milesimas(cantidadNumero) > milesimas(avance.restante);
  const cantidadValida = formatoValido && !excedeMeta;

  // Ejecuta una acción contra la API y recarga el detalle al terminar.
  const ejecutar = async (accion, textoExito) => {
    setEnviando(true);
    setError(null);
    setMensaje(null);

    try {
      await accion();
      setMensaje(textoExito);
      detalle.recargar();
      return true;
    } catch (e) {
      setError(e);
      return false;
    } finally {
      setEnviando(false);
    }
  };

  const sumarme = async () => {
    if (!cantidadValida) return;

    const cantidadEnviada = cantidadTexto.replace(',', '.');
    const ok = await ejecutar(
      () => participar(pedido.id, { usuarioId: usuario.id, cantidad: cantidadEnviada }),
      `¡Listo! Te sumaste con ${cantidadConUnidad(cantidadEnviada, unidad)}`,
    );

    if (ok) setCantidad('');
  };

  const retirarme = () =>
    ejecutar(() => retirarse(pedido.id, usuario.id), 'Te retiraste del pedido.');

  const cambiarEstado = (nuevoEstado) => {
    const { etiqueta, ayuda } = ACCIONES_ESTADO[nuevoEstado];

    if (nuevoEstado === 'CANCELLED' && !window.confirm(`${etiqueta}: ${ayuda} ¿Continuar?`)) return;

    ejecutar(
      () => cambiarEstadoPedido(pedido.id, { usuarioId: usuario.id, estado: nuevoEstado }),
      'Estado del pedido actualizado.',
    );
  };

  const nombreComunidad = comunidad?.name ?? comunidadRecibida?.name ?? 'Comunidad';

  return (
    <div className="space-y-6">
      {/* Encabezado */}
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div className="flex-1">
          <span className="text-xs tracking-wider uppercase font-bold text-[#C0603A]">
            {nombreComunidad} • Compra colectiva
          </span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">
            {pedido.title}
          </h1>
        </div>
        <div className="hidden sm:flex flex-col items-end gap-1.5">
          <span className={`text-xs font-bold px-3 py-1 rounded-full ${estado.estilo}`}>
            {estado.etiqueta}
          </span>
          <span className="text-xs text-stone-500 flex items-center gap-1">
            <Calendar className="w-3.5 h-3.5" />
            {pedido.closing_at ? `Cierra ${fechaHora(pedido.closing_at)}` : 'Sin fecha de cierre'}
          </span>
        </div>
      </div>

      {/* Estado y cierre en celular */}
      <div className="flex sm:hidden items-center justify-between">
        <span className={`text-xs font-bold px-3 py-1 rounded-full ${estado.estilo}`}>
          {estado.etiqueta}
        </span>
        <span className="text-xs text-stone-500">
          {pedido.closing_at ? `Cierra ${fechaHora(pedido.closing_at)}` : 'Sin fecha de cierre'}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Columna izquierda: progreso y detalle */}
        <div className="space-y-5 lg:col-span-2">
          <PanelIcono className="w-full h-40 rounded-3xl shadow-sm" icono={ShoppingBag} />

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-sm font-semibold text-stone-800">
                {avance.participantesActivos}{' '}
                {plural(avance.participantesActivos, 'vecino suma', 'vecinos suman')} su compra
              </p>
              <Users className="w-5 h-5 text-stone-400" />
            </div>

            <div className="flex items-end justify-between">
              <p className="text-stone-500 text-sm">
                <span className="font-serif font-bold text-4xl text-stone-900">
                  {numero(avance.comprometido)}
                </span>{' '}
                / {cantidadConUnidad(avance.meta, unidad)}
              </p>
              <span className="text-sm font-bold text-[#2D5A43]">{avance.porcentaje} %</span>
            </div>
            <BarraProgreso porcentaje={avance.porcentaje} />

            <p className="text-sm font-bold text-stone-800">
              {avance.metaAlcanzada
                ? '¡Meta alcanzada!'
                : `Faltan ${cantidadConUnidad(avance.restante, unidad)} para la meta.`}
            </p>
            <p className="text-xs text-stone-500 leading-relaxed">
              {avance.metaAlcanzada
                ? 'Quien administra el pedido puede cerrarlo y coordinar la compra con el proveedor.'
                : 'Cuando la comunidad completa la meta, se accede al precio al por mayor.'}
            </p>
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-2">
            <h3 className="font-serif font-bold text-base text-stone-900">Detalle del pedido</h3>
            <p className="text-sm text-stone-600 leading-relaxed whitespace-pre-line">
              {pedido.description || 'Este pedido no tiene descripción.'}
            </p>
            <p className="text-xs text-stone-400 pt-1">
              Creado por {nombreDeUsuario(pedido.created_by)}
            </p>
          </div>
        </div>

        {/* Columna derecha: participación */}
        <div className="space-y-5 lg:col-span-3">
          {mensaje && (
            <div
              role="status"
              className="bg-[#E1EFE6] border border-[#2D5A43]/30 text-[#2D5A43] rounded-2xl p-4 text-sm font-semibold flex items-center gap-2"
            >
              <CheckCircle2 className="w-5 h-5 shrink-0" /> {mensaje}
            </div>
          )}
          <CajaError error={error} />
          {detalle.error && <CajaError error={detalle.error} onReintentar={detalle.recargar} />}

          {/* Tu participación */}
          {participoActivamente ? (
            <div className="bg-[#E1EFE6] rounded-2xl border border-[#2D5A43]/30 p-6 space-y-4">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="w-8 h-8 text-[#2D5A43] shrink-0" />
                <div>
                  <h2 className="font-serif font-bold text-xl text-stone-900">Estás participando</h2>
                  <p className="text-sm text-stone-600">
                    Aportas{' '}
                    <strong>{cantidadConUnidad(miParticipacion.quantity, unidad)}</strong> a este
                    pedido.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={retirarme}
                disabled={enviando || !abierto}
                title={abierto ? undefined : 'El pedido está cerrado: ya no puedes retirarte'}
                className="w-full bg-white border border-stone-200 hover:border-red-400 hover:text-red-600 disabled:opacity-50 disabled:cursor-not-allowed text-stone-700 text-sm font-semibold py-3 rounded-full transition-all cursor-pointer"
              >
                {enviando ? 'Procesando...' : 'Retirarme del pedido'}
              </button>
            </div>
          ) : !abierto ? (
            <Aviso tono="alerta" className="text-sm">
              Este pedido está <strong>{estado.etiqueta.toLowerCase()}</strong> y ya no acepta
              participantes.
            </Aviso>
          ) : !esMiembro ? (
            <Aviso tono="alerta" className="text-sm">
              <strong>{usuario.nombre}</strong> no es miembro de {nombreComunidad}, así que no puede
              participar en este pedido. Pídele a un administrador que te incorpore, o cambia de
              usuario desde la cabecera.
            </Aviso>
          ) : avance.metaAlcanzada ? (
            <Aviso className="text-sm">
              La meta ya está completa: no queda cantidad disponible para sumarse.
            </Aviso>
          ) : (
            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
              <div className="space-y-1">
                <h2 className="font-serif font-bold text-xl text-stone-900">Suma tu compra</h2>
                <p className="text-xs text-stone-500">
                  {miParticipacion
                    ? 'Te habías retirado: puedes volver a sumarte con una nueva cantidad. '
                    : ''}
                  Indica cuánto quieres comprar, en {UNIDADES[unidad].nombre.toLowerCase()}. Quedan{' '}
                  {cantidadConUnidad(avance.restante, unidad)} disponibles.
                </p>
              </div>

              <div className="flex items-center justify-between gap-3 flex-wrap">
                <SelectorCantidad
                  valor={cantidad}
                  unidad={unidad}
                  restante={avance.restante}
                  onCambiar={setCantidad}
                />
                <button
                  type="button"
                  onClick={() => setCantidad(String(avance.restante))}
                  className="text-xs font-semibold text-[#2D5A43] underline hover:no-underline cursor-pointer"
                >
                  Tomar todo lo que queda
                </button>
              </div>

              {cantidadTexto !== '' && !formatoValido && (
                <p className="text-[11px] text-red-600">
                  Ingresa un número mayor que 0, con hasta 3 decimales.
                </p>
              )}
              {excedeMeta && (
                <p className="text-[11px] text-red-600">
                  Superas lo que queda disponible ({cantidadConUnidad(avance.restante, unidad)}).
                </p>
              )}

              <button
                type="button"
                onClick={sumarme}
                disabled={!cantidadValida || enviando}
                className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
              >
                <ShoppingBag className="w-4 h-4" />
                {enviando
                  ? 'Procesando...'
                  : cantidadValida
                    ? `Sumar ${cantidadConUnidad(cantidadTexto.replace(',', '.'), unidad)}`
                    : 'Indica una cantidad'}
              </button>
            </div>
          )}

          <ListaParticipantes
            participantes={participantes}
            unidad={unidad}
            usuarioId={usuario.id}
          />

          {/* Gestión del pedido (quien lo creó o administra la comunidad) */}
          {puedeGestionar && transiciones.length > 0 && (
            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3">
              <h3 className="font-serif font-bold text-base text-stone-900 flex items-center gap-2">
                <Settings2 className="w-4 h-4 text-[#2D5A43]" /> Gestionar pedido
              </h3>
              <div className="flex flex-col sm:flex-row gap-3">
                {transiciones.map((siguiente) => (
                  <button
                    key={siguiente}
                    type="button"
                    onClick={() => cambiarEstado(siguiente)}
                    disabled={enviando}
                    title={ACCIONES_ESTADO[siguiente].ayuda}
                    className={`flex-1 text-xs font-semibold py-3 rounded-xl border transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer ${
                      siguiente === 'CANCELLED'
                        ? 'border-red-200 text-red-700 hover:bg-red-50'
                        : 'border-[#2D5A43]/40 text-[#2D5A43] hover:bg-[#E1EFE6]/60'
                    }`}
                  >
                    {ACCIONES_ESTADO[siguiente].etiqueta}
                  </button>
                ))}
              </div>
            </div>
          )}

        </div>
      </div>
    </div>
  );
}
