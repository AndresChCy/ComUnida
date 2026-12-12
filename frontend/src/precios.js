// Utilidades de formato y de precios. Los montos que paga una persona son pesos chilenos ENTEROS
// (`unit_price`, `amount_due`, `amount_paid`): no se dividen ni se redondean. El precio oficial lo calcula
// el backend al crear el pedido; aquí solo se da formato y se hace una ESTIMACIÓN antes de publicarlo.

const pesos = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });

export const formatCLP = (value) => (value == null ? '—' : pesos.format(value));

export const formatNumber = (value) => Number(value || 0).toLocaleString('es-CL', { maximumFractionDigits: 3 });

const UNIDADES = { UNIT: 'uds.', KG: 'kg', G: 'g', L: 'L', ML: 'ml' };
export const etiquetaUnidad = (unit) => UNIDADES[unit] || unit || '';

// Nombre legible de una línea de pedido o de un producto del catálogo.
export const nombreProducto = (linea) =>
  linea?.product_name || linea?.name || (linea?.product_id ? `Producto ${linea.product_id.slice(0, 8)}` : 'Producto');

const PAGOS = {
  PENDING: 'Pago pendiente',
  AUTHORIZED: 'Pago autorizado',
  CAPTURED: 'Pagado',
  RELEASED: 'Retención liberada',
  EXPIRED: 'Reserva vencida',
  FAILED: 'Pago fallido',
};
export const etiquetaPago = (estado) => PAGOS[estado] || estado || '';

const ESTADOS_PEDIDO = { OPEN: 'Abierto', CLOSED: 'Cerrado', COMPLETED: 'Completado', CANCELLED: 'Cancelado' };
export const etiquetaEstadoPedido = (estado) => ESTADOS_PEDIDO[estado] || estado || 'Pedido';

// Las fechas que emite el backend a veces vienen SIN zona horaria (p. ej. `created_at` de las comunidades,
// que es UTC). `new Date('2026-12-01T10:00:00')` las leería como hora local: aquí se asume UTC.
export function fechaApi(valor) {
  if (!valor) return null;
  const texto = String(valor);
  const fecha = new Date(/(Z|[+-]\d{2}:?\d{2})$/i.test(texto) ? texto : `${texto}Z`);
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

export const formatFecha = (valor) => fechaApi(valor)?.toLocaleDateString('es-CL') ?? null;
export const formatFechaHora = (valor) => fechaApi(valor)?.toLocaleString('es-CL') ?? null;

// ¿Esta participación ocupa unidades del pedido? Debe coincidir con el backend:
// ACTIVE con pago autorizado o capturado, o sin pagar pero con la reserva vigente.
export function holdsUnits(participante) {
  if (participante.status !== 'ACTIVE') return false;
  const pago = participante.payment_status || 'PENDING';
  if (pago === 'AUTHORIZED' || pago === 'CAPTURED') return true;
  if (pago !== 'PENDING') return false;
  const hasta = fechaApi(participante.reserved_until);
  return !hasta || hasta.getTime() > Date.now();
}

// --- Estimación del precio (solo para mostrar antes de publicar el pedido) -----------------------------------
// Regla documentada: precio por unidad = (precio del lote + envío estimado) ÷ unidades del lote, redondeado
// hacia arriba, en CLP. El backend usa la oferta de menor precio por unidad que se pueda cobrar en CLP.
// El envío (puntos base: 1000 = 10 %) es configuración del backend; si cambia allí, ajuste VITE_SHIPPING_RATE_BPS.
export const SHIPPING_RATE_BPS = Number(import.meta.env.VITE_SHIPPING_RATE_BPS ?? 1000);

export function precioUnidadEstimado(oferta, bps = SHIPPING_RATE_BPS) {
  if (!oferta || oferta.currency !== 'CLP' || !(oferta.quantity > 0)) return null;
  // Aritmética entera (BigInt, en centavos) para que el redondeo hacia arriba no falle por decimales binarios.
  const centavos = BigInt(Math.round(Number(oferta.total_price) * 100));
  const numerador = centavos * BigInt(10000 + bps);
  const denominador = 1_000_000n * BigInt(oferta.quantity);
  return Number((numerador + denominador - 1n) / denominador);
}

export function mejorOferta(ofertas) {
  let mejor = null;
  let mejorPrecio = Infinity;
  (ofertas || []).forEach((oferta) => {
    const precio = precioUnidadEstimado(oferta);
    if (precio != null && precio < mejorPrecio) {
      mejor = oferta;
      mejorPrecio = precio;
    }
  });
  return mejor;
}

// Contenido de CADA unidad de una oferta, tal como lo publica el proveedor: «1 kg», «400 g».
export function formatContenidoOferta(oferta) {
  if (!oferta || oferta.unit_content == null || !oferta.content_unit) return null;
  return `${formatNumber(oferta.unit_content)} ${oferta.content_unit}`;
}
