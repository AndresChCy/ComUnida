#!/usr/bin/env node
// Mock del API Gateway de ComUnida para desarrollar y probar el frontend SIN el backend.
// Sigue el contrato de backend/services/gateway/docs/openapi.yaml (solo las operaciones que usa el frontend).
// Todo vive en memoria: al reiniciar se vuelve a los datos de ejemplo.
//
//   node mock/gateway.mjs            (o: npm run mock)
//
// Variables opcionales:
//   PORT=8000                         puerto del mock
//   FRONTEND_URL=http://localhost:5173  adonde redirige el «Webpay» falso al terminar el pago
//   MOCK_TOKEN_TTL_SECONDS=1800       duración del token (para probar el vencimiento de sesión)
//   MOCK_DEGRADED=community           simula Community caído: /me/overview responde con `degraded`
//
// Cuenta de ejemplo (ADMIN de la comunidad «Edificio Los Aromos»):  ana@example.cl / una-clave-larga-123
// Segunda cuenta (sin comunidades):                                  bruno@example.cl / otra-clave-larga-123

import { createServer } from 'node:http';
import { randomUUID } from 'node:crypto';

const PORT = Number(process.env.PORT || 8000);
const FRONTEND_URL = (process.env.FRONTEND_URL || 'http://localhost:5173').replace(/\/$/, '');
const TOKEN_TTL = Number(process.env.MOCK_TOKEN_TTL_SECONDS || 1800);
const DEGRADED = (process.env.MOCK_DEGRADED || '').split(',').filter(Boolean);
const SHIPPING_BPS = 1000;
const HOLD_MINUTES = 10;
const API = '/api/v1';

// ---------------------------------------------------------------------------------------------- datos
const now = () => new Date().toISOString();
const sinZona = () => new Date().toISOString().replace('Z', ''); // las comunidades emiten created_at sin zona

const users = [];
const communities = [];
const members = [];
const orders = [];
const participants = [];
const payments = [];

function nuevoUsuario({ email, password, rut, first_name, last_name, phone = null }) {
  const u = { id: randomUUID(), email, password, rut, first_name, last_name, phone, is_active: true, is_superuser: false, is_verified: true, created_at: now(), updated_at: now(), roles: [] };
  users.push(u);
  return u;
}
const publico = ({ password, ...u }) => u;

const ana = nuevoUsuario({ email: 'ana@example.cl', password: 'una-clave-larga-123', rut: '12345678-5', first_name: 'Ana', last_name: 'Pérez', phone: '+56912345678' });
nuevoUsuario({ email: 'bruno@example.cl', password: 'otra-clave-larga-123', rut: '11111111-1', first_name: 'Bruno', last_name: 'Soto' });

const comunidadSemilla = { id: randomUUID(), name: 'Edificio Los Aromos', description: 'Compras del barrio · Recepción: Conserjería, lun a sáb 18:00–21:00', location: 'Los Aromos 123, Concepción', is_active: true, created_at: sinZona(), created_by: ana.id, updated_at: sinZona() };
communities.push(comunidadSemilla);
members.push({ id: randomUUID(), user_id: ana.id, community_id: comunidadSemilla.id, role: 'ADMIN', status: 'ACTIVE', joined_at: now() });

const proveedor = { id: randomUUID(), name: 'Mayorista Sur' };
const oferta = (quantity, unit_of_measure, unit_content, content_unit, total_price, currency = 'CLP') =>
  ({ id: randomUUID(), quantity, unit_of_measure, unit_content: unit_content == null ? null : Number(unit_content).toFixed(3), content_unit, total_price: Number(total_price).toFixed(2), currency });
const producto = (name, brand, category, description, offers) => ({ id: randomUUID(), supplier: proveedor, name, brand, category, description, offers });

const catalog = [
  producto('Arroz grado 1', 'Don Pepe', 'Abarrotes', 'Arroz blanco de grano largo.', [oferta(20, 'bolsa', 1, 'kg', 24000)]),
  producto('Arroz integral', 'Don Pepe', 'Abarrotes', null, [oferta(10, 'bolsa', 1, 'kg', 19000)]),
  producto('Aceite vegetal', 'Chef', 'Abarrotes', 'Aceite de maravilla.', [oferta(12, 'botella', 900, 'ml', 30000), oferta(24, 'botella', 900, 'ml', 54000)]),
  producto('Lentejas', 'Campo Verde', 'Abarrotes', null, [oferta(25, 'bolsa', 1, 'kg', 40000)]),
  producto('Detergente para ropa', 'Limpio', 'Hogar', 'Detergente en polvo.', [oferta(6, 'bolsa', 3, 'kg', 36000)]),
  producto('Papel higiénico', 'Suave', null, null, [oferta(8, 'pack', 24, 'rollos', 64000)]),
  producto('Quinoa importada', 'Andes', 'Abarrotes', 'Solo se vende en dólares: el frontend no la ofrece.', [oferta(10, 'bolsa', 500, 'g', 90, 'USD')]),
];

// ---------------------------------------------------------------------------------------------- utilidades
const b64 = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url');
function emitirToken(user) {
  const iat = Math.floor(Date.now() / 1000);
  return `${b64({ alg: 'RS256', typ: 'JWT' })}.${b64({ sub: user.id, iss: 'users-service', aud: 'api-gateway', iat, exp: iat + TOKEN_TTL })}.mock-signature`;
}
function usuarioDelToken(req) {
  const [esquema, token] = (req.headers.authorization || '').split(' ');
  if (esquema?.toLowerCase() !== 'bearer' || !token) return { error: [401, 'MISSING_TOKEN'] };
  try {
    const claims = JSON.parse(Buffer.from(token.split('.')[1], 'base64url').toString());
    if (claims.exp * 1000 < Date.now()) return { error: [401, 'INVALID_TOKEN'] };
    const user = users.find((u) => u.id === claims.sub && u.is_active);
    return user ? { user } : { error: [401, 'INVALID_TOKEN'] };
  } catch {
    return { error: [401, 'INVALID_TOKEN'] };
  }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const amount = (n) => Number(n).toFixed(3);
const esCantidad = (v) => /^\d{1,9}(\.\d{1,3})?$/.test(String(v)) && Number(v) > 0;
const memberOf = (userId, communityId) => members.find((m) => m.user_id === userId && m.community_id === communityId);
const activeMember = (userId, communityId) => { const m = memberOf(userId, communityId); return m?.status === 'ACTIVE' ? m : null; };

function rutValido(valor) {
  const r = String(valor).replace(/[.\-\s]/g, '').toUpperCase();
  if (!/^\d{7,8}[\dK]$/.test(r)) return false;
  let suma = 0, f = 2;
  for (let i = r.length - 2; i >= 0; i -= 1) { suma += Number(r[i]) * f; f = f === 7 ? 2 : f + 1; }
  const res = 11 - (suma % 11);
  return r.at(-1) === (res === 11 ? '0' : res === 10 ? 'K' : String(res));
}
const normalizarRut = (v) => { const r = String(v).replace(/[.\-\s]/g, '').toUpperCase(); return `${r.slice(0, -1)}-${r.slice(-1)}`; };

// Precio por unidad: oferta CLP de menor precio por unidad; (lote + envío) ÷ unidades del lote, hacia arriba.
// Con `lot_offer_id` el precio sale de ESE lote (meta prefijada); sin él, del más barato por unidad.
function precioUnidad(prod, loteId = null) {
  let mejor = null;
  for (const o of prod.offers) {
    if (o.currency !== 'CLP') continue;
    if (loteId && o.id !== loteId) continue;
    const p = Math.ceil((Math.round(Number(o.total_price) * 100) * (10000 + SHIPPING_BPS)) / (1_000_000 * o.quantity));
    if (mejor == null || p < mejor.unit_price) mejor = { unit_price: p, offer: o };
  }
  return mejor;
}

const itemOrden = (it) => ({ product_id: it.product_id, goal_amount: amount(it.goal_amount), unit: it.unit, supplier_id: it.supplier_id, product_name: it.product_name, lot_offer_id: it.lot_offer_id, unit_price: it.unit_price });
const verOrden = (o) => ({ ...o, goal_amount: amount(o.items.reduce((s, i) => s + Number(i.goal_amount), 0)), items: o.items.map(itemOrden) });
const verParticipante = (p) => ({ ...p, quantity: amount(p.item_quantities.reduce((s, l) => s + Number(l.quantity), 0)), item_quantities: p.item_quantities.map((l) => ({ product_id: l.product_id, quantity: amount(l.quantity) })) });

function recalcularMonto(p) {
  const orden = orders.find((o) => o.id === p.order_id);
  const precios = p.item_quantities.map((l) => orden.items.find((i) => i.product_id === l.product_id)?.unit_price);
  p.amount_due = precios.some((x) => x == null) ? null : p.item_quantities.reduce((s, l, i) => s + Number(l.quantity) * precios[i], 0);
}

// ---------------------------------------------------------------------------------------------- HTTP
class HttpError extends Error { constructor(status, detail) { super(String(detail)); this.status = status; this.detail = detail; } }
const fail = (status, detail) => { throw new HttpError(status, detail); };
const campoInvalido = (loc, msg) => fail(422, [{ loc: ['body', ...loc], msg, type: 'value_error' }]);

async function leerCuerpo(req) {
  const partes = [];
  for await (const c of req) partes.push(c);
  const texto = Buffer.concat(partes).toString();
  if (!texto) return {};
  if ((req.headers['content-type'] || '').includes('application/json')) {
    try { return JSON.parse(texto); } catch { return fail(422, 'JSON inválido'); }
  }
  return Object.fromEntries(new URLSearchParams(texto));
}

const rutas = [];
const ruta = (metodo, patron, { auth = true } = {}, manejador) => rutas.push({ metodo, re: new RegExp(`^${patron.replace(/\{(\w+)\}/g, '(?<$1>[^/]+)')}$`), auth, manejador });

// --- Autenticación (Users)
ruta('POST', `${API}/auth/register`, { auth: false }, async ({ body }) => {
  const { email, password, rut, first_name, last_name, phone } = body;
  if (!email || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) campoInvalido(['email'], 'correo mal formado');
  if (!first_name?.trim()) campoInvalido(['first_name'], 'campo requerido');
  if (!last_name?.trim()) campoInvalido(['last_name'], 'campo requerido');
  if (!rutValido(rut)) campoInvalido(['rut'], 'RUT inválido (formato o dígito verificador)');
  if (phone && !/^\d{8,15}$/.test(String(phone).replace(/\D/g, ''))) campoInvalido(['phone'], 'teléfono fuera de 8–15 dígitos');
  if (users.some((u) => u.email.toLowerCase() === email.toLowerCase())) fail(400, 'REGISTER_USER_ALREADY_EXISTS');
  if (users.some((u) => u.rut === normalizarRut(rut))) fail(400, 'USER_RUT_ALREADY_EXISTS');
  if (!password || password.length < 10 || password.length > 128) fail(400, { code: 'REGISTER_INVALID_PASSWORD', reason: 'Debe tener entre 10 y 128 caracteres' });
  if (password.toLowerCase().includes(email.toLowerCase())) fail(400, { code: 'REGISTER_INVALID_PASSWORD', reason: 'No debe contener el correo' });
  const u = nuevoUsuario({ email, password, rut: normalizarRut(rut), first_name: first_name.trim(), last_name: last_name.trim(), phone: phone || null });
  return [201, { id: u.id, email: u.email, first_name: u.first_name, last_name: u.last_name, is_active: true, is_verified: true }];
});

ruta('POST', `${API}/auth/login`, { auth: false }, async ({ body, req }) => {
  if (!(req.headers['content-type'] || '').includes('application/x-www-form-urlencoded')) campoInvalido(['username'], 'el login es un formulario, no JSON');
  const u = users.find((x) => x.email.toLowerCase() === String(body.username || '').toLowerCase());
  if (!u || u.password !== body.password || !u.is_active) fail(400, 'LOGIN_BAD_CREDENTIALS');
  return [200, { access_token: emitirToken(u), token_type: 'bearer' }];
});

ruta('GET', `${API}/users/me`, {}, ({ user }) => [200, publico(user)]);

ruta('GET', `${API}/me/overview`, {}, ({ user }) => {
  if (DEGRADED.includes('community')) return [200, { user: publico(user), communities: null, degraded: ['community'] }];
  const ids = members.filter((m) => m.user_id === user.id && m.status === 'ACTIVE').map((m) => m.community_id);
  return [200, { user: publico(user), communities: communities.filter((c) => ids.includes(c.id) && c.is_active), degraded: [] }];
});

// --- Comunidades
ruta('GET', `${API}/communities`, {}, () => [200, communities.filter((c) => c.is_active)]);
ruta('POST', `${API}/communities`, {}, ({ body, user }) => {
  if (body.created_by && body.created_by !== user.id) fail(403, 'created_by no coincide con el token');
  const name = String(body.name || '').trim();
  const location = String(body.location || '').trim();
  if (!name) campoInvalido(['name'], 'no puede quedar vacío');
  if (!location) campoInvalido(['location'], 'no puede quedar vacío');
  const c = { id: randomUUID(), name, description: body.description ?? null, location, is_active: true, created_at: sinZona(), created_by: user.id, updated_at: sinZona() };
  communities.push(c);
  members.push({ id: randomUUID(), user_id: user.id, community_id: c.id, role: 'ADMIN', status: 'ACTIVE', joined_at: now() });
  return [201, c];
});
const comunidadOr404 = (id) => communities.find((c) => c.id === id && c.is_active) ?? fail(404, 'Comunidad no encontrada');
ruta('GET', `${API}/communities/{id}`, {}, ({ params }) => [200, comunidadOr404(params.id)]);
ruta('GET', `${API}/communities/{id}/members`, {}, ({ params }) => { comunidadOr404(params.id); return [200, members.filter((m) => m.community_id === params.id)]; });
ruta('POST', `${API}/communities/{id}/members`, {}, ({ params, body, user }) => {
  comunidadOr404(params.id);
  if (!activeMember(user.id, params.id) || memberOf(user.id, params.id).role !== 'ADMIN') fail(403, 'Solo un ADMIN de la comunidad puede incorporar miembros');
  if (!UUID.test(String(body.user_id))) campoInvalido(['user_id'], 'UUID inválido');
  if (!users.some((u) => u.id === body.user_id && u.is_active)) fail(404, 'Usuario no encontrado');
  if (memberOf(body.user_id, params.id)) fail(409, 'El usuario ya es miembro de la comunidad');
  const m = { id: randomUUID(), user_id: body.user_id, community_id: params.id, role: body.role || 'MEMBER', status: 'ACTIVE', joined_at: now() };
  members.push(m);
  return [201, m];
});

// --- Catálogo
ruta('GET', `${API}/catalog`, {}, ({ query }) => {
  const nombre = (query.get('name') || '').toLowerCase();
  const categoria = query.get('category');
  const limit = Number(query.get('limit') || 100);
  const offset = Number(query.get('offset') || 0);
  const lista = catalog.filter((p) => (!nombre || p.name.toLowerCase().includes(nombre)) && (!categoria || p.category === categoria));
  return [200, lista.slice(offset, offset + limit)];
});

// --- Pedidos
ruta('POST', `${API}/orders`, {}, ({ body, user }) => {
  if (body.created_by && body.created_by !== user.id) fail(403, 'created_by no coincide con el token');
  const comunidad = comunidadOr404(body.community_id);
  if (!activeMember(user.id, comunidad.id)) fail(403, 'Solo un miembro activo puede crear pedidos');
  const title = String(body.title || '').trim();
  if (!title) campoInvalido(['title'], 'no puede quedar vacío');
  if (!body.closing_at) campoInvalido(['closing_at'], 'es obligatoria');
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(body.closing_at)) fail(422, 'closing_at debe incluir zona horaria');
  if (new Date(body.closing_at).getTime() <= Date.now()) fail(422, 'closing_at debe ser una fecha futura');
  if (new Date(body.closing_at).getTime() > Date.now() + 7 * 86_400_000) fail(422, 'closing_at no puede ser más de 7 días después de hoy');
  const items = (body.items || []).map((it) => {
    if (!UUID.test(String(it.product_id))) fail(422, 'product_id debe ser un UUID de producto del catálogo');
    const prod = catalog.find((p) => p.id === it.product_id) ?? fail(404, 'Producto no disponible en el catálogo');
    if (!esCantidad(it.goal_amount)) campoInvalido(['items', 'goal_amount'], 'cantidad inválida');
    if (it.lot_offer_id && !prod.offers.some((o) => o.id === it.lot_offer_id)) fail(404, 'Lote no encontrado para ese producto');
    const precio = precioUnidad(prod, it.lot_offer_id);
    if (it.lot_offer_id && !precio) fail(422, 'El lote elegido no se puede cobrar en CLP');
    if (it.lot_offer_id && Number(it.goal_amount) !== precio.offer.quantity) fail(422, 'goal_amount debe coincidir con el contenido del lote elegido');
    return { product_id: prod.id, goal_amount: Number(it.goal_amount), unit: it.unit || 'UNIT', supplier_id: prod.supplier.id, product_name: prod.name, lot_offer_id: precio?.offer.id ?? null, unit_price: precio?.unit_price ?? null };
  });
  const o = { id: randomUUID(), community_id: comunidad.id, created_by: user.id, title, description: body.description ?? null, unit: 'UNIT', items, status: 'OPEN', closing_at: body.closing_at ?? null, created_at: now(), updated_at: now() };
  orders.push(o);
  return [201, verOrden(o)];
});
const ordenOr404 = (id) => orders.find((o) => o.id === id) ?? fail(404, 'Pedido no encontrado');
ruta('GET', `${API}/orders/{id}`, {}, ({ params }) => [200, verOrden(ordenOr404(params.id))]);
ruta('GET', `${API}/communities/{id}/orders`, {}, ({ params }) => { comunidadOr404(params.id); return [200, orders.filter((o) => o.community_id === params.id).map(verOrden)]; });

const TRANSICIONES = { OPEN: ['CLOSED', 'CANCELLED'], CLOSED: ['COMPLETED', 'CANCELLED'], COMPLETED: [], CANCELLED: [] };
ruta('PATCH', `${API}/orders/{id}/status`, {}, ({ params, body, user }) => {
  const o = ordenOr404(params.id);
  const m = activeMember(user.id, o.community_id);
  if (o.created_by !== user.id && m?.role !== 'ADMIN') fail(403, 'Solo el creador o un ADMIN de la comunidad puede cambiar el estado');
  if (!TRANSICIONES[o.status].includes(body.status)) fail(409, `Transición inválida: ${o.status} → ${body.status}`);
  o.status = body.status;
  o.updated_at = now();
  return [200, verOrden(o)];
});

// --- Participantes
const abierto = (o) => o.status === 'OPEN' && (!o.closing_at || new Date(o.closing_at).getTime() > Date.now());
ruta('GET', `${API}/orders/{id}/participants`, {}, ({ params }) => { ordenOr404(params.id); return [200, participants.filter((p) => p.order_id === params.id).map(verParticipante)]; });
ruta('POST', `${API}/orders/{id}/participants`, {}, ({ params, body, user }) => {
  const o = ordenOr404(params.id);
  if (body.user_id && body.user_id !== user.id) fail(403, 'user_id no coincide con el token');
  if (!activeMember(user.id, o.community_id)) fail(403, 'Solo los miembros de la comunidad participan en sus pedidos');
  if (!abierto(o)) fail(409, 'El pedido no está abierto');
  const previo = participants.find((p) => p.order_id === o.id && p.user_id === user.id);
  if (previo?.status === 'ACTIVE') fail(409, 'Ya tienes una participación activa en este pedido');
  const lineas = (body.items || []).map((l) => {
    if (!o.items.some((i) => i.product_id === l.product_id)) fail(422, 'product_id no pertenece al pedido');
    if (!esCantidad(l.quantity)) campoInvalido(['items', 'quantity'], 'cantidad inválida');
    return { product_id: l.product_id, quantity: Number(l.quantity) };
  });
  if (!lineas.length) fail(422, 'Indica al menos un producto');
  for (const it of o.items) {
    const pedido = lineas.filter((l) => l.product_id === it.product_id).reduce((s, l) => s + l.quantity, 0);
    const sumado = participants.filter((p) => p.order_id === o.id && p.status === 'ACTIVE').flatMap((p) => p.item_quantities).filter((l) => l.product_id === it.product_id).reduce((s, l) => s + Number(l.quantity), 0);
    if (sumado + pedido > it.goal_amount) fail(409, 'La cantidad solicitada supera la meta del producto');
  }
  const p = previo ?? { id: randomUUID(), order_id: o.id, user_id: user.id, amount_paid: 0 };
  Object.assign(p, { item_quantities: lineas, status: 'ACTIVE', joined_at: now(), payment_status: 'PENDING', reserved_until: null });
  recalcularMonto(p);
  if (!previo) participants.push(p);
  return [201, verParticipante(p)];
});
ruta('DELETE', `${API}/orders/{id}/participants/{uid}`, {}, ({ params, user }) => {
  const o = ordenOr404(params.id);
  if (params.uid !== user.id) fail(403, 'Solo puedes retirarte tú mismo');
  const p = participants.find((x) => x.order_id === o.id && x.user_id === user.id) ?? fail(404, 'No participas en este pedido');
  if (p.status === 'WITHDRAWN' || !abierto(o)) fail(409, 'Ya te habías retirado o el pedido está cerrado');
  if (p.amount_paid > 0) fail(409, 'Una participación pagada no puede retirarse');
  p.status = 'WITHDRAWN';
  return [200, verParticipante(p)];
});

// --- Pagos (Webpay falso)
ruta('POST', `${API}/payments`, {}, ({ body, user, origin }) => {
  const o = ordenOr404(body.order_id);
  if (body.user_id && body.user_id !== user.id) fail(403, 'user_id no coincide con el token');
  if (!activeMember(user.id, o.community_id)) fail(403, 'No eres miembro de la comunidad');
  const p = participants.find((x) => x.order_id === o.id && x.user_id === user.id && x.status === 'ACTIVE') ?? fail(404, 'No participas en este pedido');
  if (o.status !== 'OPEN') fail(409, 'El pedido está cerrado');
  if (p.amount_due == null) fail(422, 'El pedido no tiene precios');
  const falta = p.amount_due - p.amount_paid;
  if (falta <= 0) fail(409, 'No hay nada que pagar');
  p.reserved_until = new Date(Date.now() + HOLD_MINUTES * 60_000).toISOString();
  payments.filter((x) => x.participant_id === p.id && x.status === 'CREATED').forEach((x) => { x.status = 'FAILED'; });
  const pago = { id: randomUUID(), order_id: o.id, participant_id: p.id, amount: falta, status: 'CREATED', token: randomUUID().replaceAll('-', '') };
  payments.push(pago);
  return [201, { id: pago.id, order_id: o.id, amount: falta, status: 'CREATED', token: pago.token, url: `${origin}/mock-webpay` }];
});

ruta('GET', `${API}/payments/return`, { auth: false }, ({ query }) => retornoWebpay(Object.fromEntries(query)));
ruta('POST', `${API}/payments/return`, { auth: false }, ({ body }) => retornoWebpay(body));

// Igual que el backend: con la meta de CADA línea completa y todos los participantes pagados, OPEN → CLOSED.
function cerrarSiTodoPagado(o) {
  if (!o || o.status !== 'OPEN') return;
  const ocupan = participants.filter((x) => x.order_id === o.id && x.status === 'ACTIVE');
  if (!ocupan.length || ocupan.some((x) => x.payment_status !== 'CAPTURED')) return;
  const completa = o.items.every((it) => ocupan.reduce((sum, x) => sum + x.item_quantities.filter((l) => l.product_id === it.product_id).reduce((t, l) => t + Number(l.quantity), 0), 0) === Number(it.goal_amount));
  if (completa) o.status = 'CLOSED';
}

function retornoWebpay(datos) {
  const pago = payments.find((x) => x.token === (datos.token_ws || datos.TBK_TOKEN));
  let resultado = 'error';
  if (pago) {
    const p = participants.find((x) => x.id === pago.participant_id);
    if (datos.TBK_TOKEN) { pago.status = 'FAILED'; resultado = 'cancelado'; }
    else if (pago.status === 'CAPTURED') resultado = 'aprobado'; // idempotente
    else if (datos.resultado === 'rechazar') { pago.status = 'FAILED'; resultado = 'rechazado'; }
    else {
      pago.status = 'CAPTURED';
      p.amount_paid += pago.amount;
      if (p.amount_paid >= p.amount_due) p.payment_status = 'CAPTURED';
      cerrarSiTodoPagado(orders.find((o) => o.id === pago.order_id));
      resultado = 'aprobado';
    }
  }
  const destino = `${FRONTEND_URL}/?pago=${resultado}${pago ? `&pedido=${pago.order_id}` : ''}`;
  return [303, null, { Location: destino }];
}

// Página del «Webpay» falso: recibe `token_ws` por POST (como Transbank) y ofrece los tres desenlaces.
function paginaWebpay(token) {
  const link = (texto, qs) => `<a href="${API}/payments/return?${qs}" style="display:block;margin:8px 0;padding:12px;border:1px solid #999;border-radius:8px;text-align:center;text-decoration:none;color:#111">${texto}</a>`;
  return `<!doctype html><meta charset="utf-8"><title>Webpay (mock)</title><body style="font-family:sans-serif;max-width:360px;margin:60px auto"><h2>Webpay Plus · mock</h2><p>Token: <code id="token">${token}</code></p>${link('Pagar (aprobar)', `token_ws=${token}`)}${link('Rechazar tarjeta', `token_ws=${token}&resultado=rechazar`)}${link('Anular el pago', `TBK_TOKEN=${token}&TBK_ORDEN_COMPRA=x`)}</body>`;
}

// ---------------------------------------------------------------------------------------------- servidor
const servidor = createServer(async (req, res) => {
  const requestId = req.headers['x-request-id'] || randomUUID();
  const origenPermitido = req.headers.origin || '*';
  const base = {
    'X-Request-ID': requestId,
    'X-Content-Type-Options': 'nosniff',
    'Access-Control-Allow-Origin': origenPermitido,
    'Access-Control-Expose-Headers': 'X-Request-ID',
    Vary: 'Origin',
  };
  const responder = (status, cuerpo, extra = {}) => {
    const json = cuerpo !== null && typeof cuerpo === 'object';
    res.writeHead(status, { ...base, ...(json ? { 'Content-Type': 'application/json' } : {}), ...extra });
    res.end(json ? JSON.stringify(cuerpo) : (cuerpo ?? ''));
  };

  try {
    const url = new URL(req.url, `http://${req.headers.host}`);
    const origin = `http://${req.headers.host}`;

    if (req.method === 'OPTIONS') {
      return responder(204, null, { 'Access-Control-Allow-Methods': 'GET,POST,PUT,PATCH,DELETE', 'Access-Control-Allow-Headers': 'Authorization,Content-Type,X-Request-ID' });
    }
    if (url.pathname === '/health') return responder(200, { status: 'ok' });
    if (url.pathname === '/mock-webpay') {
      const datos = req.method === 'POST' ? await leerCuerpo(req) : Object.fromEntries(url.searchParams);
      return responder(200, paginaWebpay(datos.token_ws || ''), { 'Content-Type': 'text/html; charset=utf-8' });
    }

    const path = url.pathname.replace(/\/+$/, '');
    const entrada = rutas.map((r) => ({ r, m: r.metodo === req.method ? path.match(r.re) : null })).find((x) => x.m);
    if (!entrada) return responder(404, { detail: 'NOT_FOUND' });

    let user = null;
    if (entrada.r.auth) {
      const auth = usuarioDelToken(req);
      if (auth.error) return responder(auth.error[0], { detail: auth.error[1] }, { 'WWW-Authenticate': 'Bearer' });
      user = auth.user;
    }
    const body = req.method === 'GET' || req.method === 'DELETE' ? {} : await leerCuerpo(req);
    const [status, cuerpo, extra] = await entrada.r.manejador({ req, params: entrada.m.groups ?? {}, query: url.searchParams, body, user, origin });
    return responder(status, cuerpo, extra);
  } catch (e) {
    if (e instanceof HttpError) return responder(e.status, { detail: e.detail });
    console.error(e);
    return responder(500, { detail: 'Error interno del mock' });
  }
});

servidor.listen(PORT, () => {
  console.log(`Mock del API Gateway en http://localhost:${PORT}  (API: ${API})`);
  console.log(`  frontend esperado en ${FRONTEND_URL} · token de ${TOKEN_TTL}s${DEGRADED.length ? ` · degradado: ${DEGRADED}` : ''}`);
  console.log('  cuenta de ejemplo: ana@example.cl / una-clave-larga-123 (ADMIN de «Edificio Los Aromos»)');
});
