import { del, get, patch, post } from './client';

export const listarPedidosDeComunidad = (comunidadId) =>
  get(`/communities/${comunidadId}/orders`);

export const obtenerPedido = (pedidoId) => get(`/orders/${pedidoId}`);

// Las cantidades se envían como texto para no perder precisión decimal.
export const crearPedido = ({
  comunidadId,
  creadoPor,
  titulo,
  descripcion,
  meta,
  unidad,
  cierraEn,
}) =>
  post('/orders', {
    community_id: comunidadId,
    created_by: creadoPor,
    title: titulo,
    description: descripcion || null,
    goal_amount: String(meta),
    unit: unidad,
    closing_at: cierraEn ?? null, // ISO 8601 con zona horaria
  });

export const cambiarEstadoPedido = (pedidoId, { usuarioId, estado }) =>
  patch(`/orders/${pedidoId}/status`, { user_id: usuarioId, status: estado });

export const listarParticipantes = (pedidoId) => get(`/orders/${pedidoId}/participants`);

export const participar = (pedidoId, { usuarioId, cantidad }) =>
  post(`/orders/${pedidoId}/participants`, {
    user_id: usuarioId,
    quantity: String(cantidad),
  });

export const retirarse = (pedidoId, usuarioId) =>
  del(`/orders/${pedidoId}/participants/${usuarioId}`);

// La API no entrega el avance de un pedido (cuánto se ha comprometido), así que
// se calcula con sus participantes. Es una consulta extra por pedido.
export async function listarPedidosConParticipantes(comunidadId) {
  const pedidos = await listarPedidosDeComunidad(comunidadId);

  return Promise.all(
    pedidos.map(async (pedido) => ({
      pedido,
      participantes: await listarParticipantes(pedido.id),
    })),
  );
}
