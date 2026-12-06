// Utilidades de presentación (formatos, etiquetas y cálculos de avance).

export const UNIDADES = {
  UNIT: { corta: 'uds.', nombre: 'Unidades', paso: 1 },
  KG: { corta: 'kg', nombre: 'Kilogramos (kg)', paso: 1 },
  G: { corta: 'g', nombre: 'Gramos (g)', paso: 100 },
  L: { corta: 'L', nombre: 'Litros (L)', paso: 1 },
  ML: { corta: 'ml', nombre: 'Mililitros (ml)', paso: 100 },
};

export const ESTADOS_PEDIDO = {
  OPEN: { etiqueta: 'Abierto', estilo: 'bg-[#E1EFE6] text-[#2D5A43]' },
  CLOSED: { etiqueta: 'Cerrado', estilo: 'bg-amber-100 text-amber-800' },
  COMPLETED: { etiqueta: 'Completado', estilo: 'bg-sky-100 text-sky-800' },
  CANCELLED: { etiqueta: 'Cancelado', estilo: 'bg-stone-200 text-stone-600' },
};

// Mismas transiciones que valida el backend (ALLOWED_TRANSITIONS).
export const TRANSICIONES = {
  OPEN: ['CLOSED', 'CANCELLED'],
  CLOSED: ['COMPLETED', 'CANCELLED'],
  COMPLETED: [],
  CANCELLED: [],
};

export const ACCIONES_ESTADO = {
  CLOSED: { etiqueta: 'Cerrar pedido', ayuda: 'Ya no se aceptarán participantes.' },
  COMPLETED: { etiqueta: 'Marcar como completado', ayuda: 'El pedido se entregó y finalizó.' },
  CANCELLED: { etiqueta: 'Cancelar pedido', ayuda: 'No se puede deshacer.' },
};

export const ROLES = { ADMIN: 'Administrador', MEMBER: 'Miembro' };

export const ESTADOS_MEMBRESIA = { ACTIVE: 'Activo', PENDING: 'Pendiente', REMOVED: 'Retirado' };

export const plural = (n, singular, pluralTexto) => (n === 1 ? singular : pluralTexto);

// "72.5" -> "72,5". Las cantidades llegan como texto ("72.500"): se pasan a
// número solo para mostrarlas.
export const numero = (valor) =>
  Number(valor).toLocaleString('es-CL', { maximumFractionDigits: 3 });

export const formatoCLP = (valor) => `$${Number(valor).toLocaleString('es-CL')}`;

export const cantidadConUnidad = (valor, unidad) =>
  `${numero(valor)} ${UNIDADES[unidad]?.corta ?? unidad}`;

// Las fechas sin zona horaria (communities.created_at) son UTC según el contrato.
export function parsearFecha(iso) {
  const tieneZona = /(Z|[+-]\d{2}:?\d{2})$/.test(iso);
  return new Date(tieneZona ? iso : `${iso}Z`);
}

export const fechaCorta = (iso) =>
  parsearFecha(iso).toLocaleDateString('es-CL', { day: 'numeric', month: 'short' });

export const fechaHora = (iso) =>
  parsearFecha(iso).toLocaleString('es-CL', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

export const mesYAnio = (iso) =>
  parsearFecha(iso).toLocaleDateString('es-CL', { month: 'long', year: 'numeric' });

export const esFechaFutura = (iso) => parsearFecha(iso).getTime() > Date.now();

// Un pedido acepta participantes si está OPEN y no venció su fecha de cierre
// (el backend evalúa la fecha en cada operación; el estado no cambia solo).
export function pedidoAbierto(pedido) {
  if (pedido.status !== 'OPEN') return false;

  return pedido.closing_at === null || esFechaFutura(pedido.closing_at);
}

export function etiquetaEstado(pedido) {
  if (pedido.status === 'OPEN' && !pedidoAbierto(pedido)) {
    return { etiqueta: 'Plazo vencido', estilo: ESTADOS_PEDIDO.CLOSED.estilo };
  }

  return ESTADOS_PEDIDO[pedido.status];
}

// Avance de un pedido a partir de sus participantes (solo cuentan los ACTIVE).
export function calcularAvance(pedido, participantes) {
  const activos = participantes.filter((p) => p.status === 'ACTIVE');
  const meta = Number(pedido.goal_amount);
  const comprometido = activos.reduce((suma, p) => suma + Number(p.quantity), 0);
  const restante = Math.max(meta - comprometido, 0);

  return {
    meta,
    comprometido,
    restante,
    porcentaje: meta > 0 ? Math.round((comprometido / meta) * 100) : 0,
    participantesActivos: activos.length,
    metaAlcanzada: restante === 0,
  };
}

// Más recientes primero; los abiertos antes que el historial.
export const ordenarPedidos = (a, b) =>
  Number(pedidoAbierto(b)) - Number(pedidoAbierto(a)) ||
  parsearFecha(b.created_at) - parsearFecha(a.created_at);
