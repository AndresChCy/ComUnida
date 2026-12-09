// Utilidades de precios y cantidades. Los montos son pesos chilenos enteros;
// el cálculo oficial lo hace el backend (POST /orders/quote y al crear el pedido),
// aquí solo se da formato y se muestran sus resultados.

const pesos = new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 });

export const formatCLP = (value) => (value == null ? '—' : pesos.format(value));

export const formatNumber = (value) => Number(value || 0).toLocaleString('es-CL', { maximumFractionDigits: 3 });

const UNIDADES = { UNIT: 'uds.', KG: 'kg', G: 'g', L: 'L', ML: 'ml' };
export const etiquetaUnidad = (unit) => UNIDADES[unit] || unit || '';

// Nombre legible de una línea de pedido o de un producto del catálogo.
export const nombreProducto = (linea) =>
  linea?.product_name || linea?.name || (linea?.product_id ? `Producto ${linea.product_id}` : 'Producto');

const PAGOS = {
  PENDING: 'Pago pendiente',
  AUTHORIZED: 'Pago autorizado',
  CAPTURED: 'Pagado',
  RELEASED: 'Retención liberada',
  EXPIRED: 'Reserva vencida',
  FAILED: 'Pago fallido',
};
export const etiquetaPago = (estado) => PAGOS[estado] || estado || '';

// ¿Esta participación ocupa unidades del pedido? Debe coincidir con el backend:
// ACTIVE con pago autorizado o capturado, o sin pagar pero con la reserva vigente.
export function holdsUnits(participante) {
  if (participante.status !== 'ACTIVE') return false;
  const pago = participante.payment_status || 'PENDING';
  if (pago === 'AUTHORIZED' || pago === 'CAPTURED') return true;
  if (pago !== 'PENDING') return false;
  return !participante.reserved_until || new Date(participante.reserved_until).getTime() > Date.now();
}

// Contenido de CADA unidad de un producto (peso o volumen). El backend lo
// entrega como entero en gramos (G) o mililitros (ML); aquí se muestra en kg o L
// cuando corresponde: 1000 G -> "1 kg", 1500 ML -> "1,5 L", 400 G -> "400 g".
export function formatContenido(cantidad, unidad) {
  if (cantidad == null || !unidad) return null;
  const grande = unidad === 'G' ? 'kg' : 'L';
  const chica = unidad === 'G' ? 'g' : 'ml';
  if (cantidad >= 1000) return `${formatNumber(cantidad / 1000)} ${grande}`;
  return `${formatNumber(cantidad)} ${chica}`;
}

// Unidades extra apartadas de quien ya pagó, mientras su apartado sigue vigente.
export function extraVigente(participante) {
  if (!participante?.pending_items?.length) return false;
  return !participante.reserved_until || new Date(participante.reserved_until).getTime() > Date.now();
}

// Lo que falta pagar ahora (pesos): total propio + extra apartado - lo ya pagado.
// Lo calcula igual el backend al iniciar el pago; aquí solo se muestra.
export function porPagar(participante) {
  if (!participante || participante.amount_due == null) return 0;
  const extra = extraVigente(participante) ? participante.pending_amount || 0 : 0;
  return Math.max(participante.amount_due + extra - (participante.amount_paid || 0), 0);
}

// Hora (HH:MM) hasta la que están apartadas las unidades.
export const horaLimite = (iso) =>
  iso ? new Date(iso).toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' }) : '';
