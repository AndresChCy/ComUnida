import { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, Plus, Calendar, Users, MapPin, CheckCircle2, CreditCard, X } from 'lucide-react';
import { apiGet, apiPost, apiDelete, apiPatch, DEMO_USER_ID } from '../api';
import { formatCLP, formatNumber, formatContenido, etiquetaUnidad, nombreProducto, etiquetaPago, holdsUnits, extraVigente, porPagar, horaLimite } from '../precios';

// Pedido y participantes más recientes del servidor.
async function cargarPedido(orderId) {
  const [order, participants] = await Promise.all([
    apiGet(`/orders/${orderId}`),
    apiGet(`/orders/${orderId}/participants`),
  ]);
  return { order, participants };
}

// Envía el navegador a Webpay (entorno de pruebas de Transbank) con el token del pago.
function enviarAWebpay(url, token) {
  const form = document.createElement('form');
  form.method = 'POST';
  form.action = url;
  const campo = document.createElement('input');
  campo.type = 'hidden';
  campo.name = 'token_ws';
  campo.value = token;
  form.appendChild(campo);
  document.body.appendChild(form);
  form.submit();
}

// Resultado del pago al volver de Transbank (parámetro ?pago= de la dirección).
const AVISOS_PAGO = {
  aprobado: ['ok', '¡Pago aprobado! Tus unidades ya son tuyas.'],
  rechazado: ['error', 'El pago fue rechazado. Tus unidades siguen apartadas unos minutos: puedes intentarlo de nuevo.'],
  cancelado: ['error', 'Cancelaste el pago. Tus unidades siguen apartadas unos minutos: puedes pagar cuando quieras.'],
  expirado: ['error', 'Se agotó el tiempo para pagar. Si tus unidades siguen apartadas, puedes volver a intentarlo.'],
  error: ['error', 'No pudimos confirmar el pago. Revisa el estado de tu participación e inténtalo de nuevo.'],
};

const lotesOk = (v) => /^\d+$/.test(String(v ?? '')) && Number(v) > 0;

export default function Compra({ pedido, comunidad, onVolver, aviso, onCerrarAviso }) {
  const [order, setOrder] = useState(pedido);
  const [participants, setParticipants] = useState([]);
  const [quantities, setQuantities] = useState({});
  const [legacyQuantity, setLegacyQuantity] = useState('1');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const aplicar = useCallback(({ order: fresh, participants: people }) => {
    setOrder(fresh); setParticipants(people);
    setQuantities((current) => {
      const next = { ...current };
      (fresh.items || []).forEach((item) => { if (next[item.product_id] === undefined) next[item.product_id] = '0'; });
      return next;
    });
  }, []);
  const refresh = async () => aplicar(await cargarPedido(pedido.id));
  useEffect(() => {
    let activo = true;
    cargarPedido(pedido.id)
      .then((datos) => { if (activo) aplicar(datos); })
      .catch((e) => { if (activo) setError(e.message); });
    return () => { activo = false; };
  }, [pedido.id, aplicar]);

  const activeParticipants = participants.filter(holdsUnits);
  const mine = activeParticipants.find((p) => p.user_id === DEMO_USER_ID);
  const nombreDe = (productId) => nombreProducto((order.items || []).find((i) => i.product_id === productId) || { product_id: productId });
  const precioDe = (productId) => (order.items || []).find((i) => i.product_id === productId)?.unit_price ?? null;
  const conPrecio = (order.items || []).some((item) => item.unit_price != null);
  // Con precio, las unidades son enteras y no pueden superar las disponibles.
  const cantidadTexto = (item) => String(quantities[item.product_id] ?? '0');
  const cantidadInvalida = (item) => {
    const q = cantidadTexto(item);
    if (item.unit_price == null) return false;
    if (q === '') return false;
    return !/^\d+$/.test(q) || Number(q) > item.remaining;
  };
  function cambiarCantidad(item, crudo) {
    if (item.unit_price != null && !/^\d*$/.test(crudo)) return;
    let valor = item.unit_price != null ? crudo.replace(/^0+(?=\d)/, '') : crudo;
    if (item.unit_price != null && valor !== '' && Number(valor) > item.remaining) valor = String(item.remaining);
    setQuantities((current) => ({ ...current, [item.product_id]: valor }));
  }
  const pagado = mine && ['AUTHORIZED', 'CAPTURED'].includes(mine.payment_status);
  const totalAPagar = (order.items || []).reduce((sum, item) => sum + (item.unit_price != null && lotesOk(quantities[item.product_id]) ? Number(quantities[item.product_id]) * item.unit_price : 0), 0);
  const committedLegacy = activeParticipants.reduce((sum, p) => sum + Number(p.quantity), 0);
  const remainingLegacy = Math.max(Number(order.goal_amount) - committedLegacy, 0);
  const productProgress = (order.items || []).map((item) => {
    const committed = activeParticipants.reduce((sum, participant) => sum + (participant.item_quantities || [])
      .filter((line) => line.product_id === item.product_id).reduce((subtotal, line) => subtotal + Number(line.quantity), 0), 0);
    return { ...item, committed, remaining: Math.max(Number(item.goal_amount) - committed, 0) };
  });

  async function join() {
    setBusy(true); setError('');
    try {
      const body = order.items?.length
        ? { user_id: DEMO_USER_ID, items: order.items.map((item) => ({ product_id: item.product_id, quantity: quantities[item.product_id] || '0' })).filter((line) => Number(line.quantity) > 0) }
        : { user_id: DEMO_USER_ID, quantity: legacyQuantity };
      if (productProgress.some(cantidadInvalida)) throw new Error('Las cantidades deben ser números enteros y no superar las unidades disponibles.');
      if (order.items?.length && !body.items.length) throw new Error('Ingresa una cantidad para al menos un producto.');
      await apiPost(`/orders/${order.id}/participants`, body);
      setQuantities((current) => Object.fromEntries(Object.keys(current).map((id) => [id, '0'])));
      if (conPrecio) {
        // Se paga justo después de elegir las unidades.
        try { await irAPagar(); return; } catch (e) { setError(`Tus unidades quedaron apartadas, pero no se pudo iniciar el pago: ${e.message}`); }
      }
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  // Campo de unidades de un producto (para unirse o para sumar más).
  const campoCantidad = (item) => <label key={item.product_id} className="block text-xs font-semibold text-stone-700">{nombreProducto(item)}<span className="block text-[11px] font-normal text-stone-500 mt-1">Disponibles: {formatNumber(item.remaining)} {etiquetaUnidad(item.unit)}{item.unit_price != null && ` · ${formatCLP(item.unit_price)} c/u`}</span><input type="number" inputMode={item.unit_price != null ? 'numeric' : 'decimal'} onKeyDown={(e) => { if (item.unit_price != null && ['.', ',', 'e', 'E', '+', '-'].includes(e.key)) e.preventDefault(); }} min="0" max={item.remaining} step={item.unit_price != null ? 1 : 0.001} disabled={item.remaining <= 0} value={quantities[item.product_id] ?? '0'} onChange={(e) => cambiarCantidad(item, e.target.value)} className="mt-2 w-full disabled:opacity-50 bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43]"/></label>;

  async function addMore() {
    setBusy(true); setError('');
    try {
      if (productProgress.some(cantidadInvalida)) throw new Error('Las cantidades deben ser números enteros y no superar las unidades disponibles.');
      const items = order.items.map((item) => ({ product_id: item.product_id, quantity: quantities[item.product_id] || '0' })).filter((line) => Number(line.quantity) > 0);
      if (!items.length) throw new Error('Ingresa cuántas unidades más quieres sumar.');
      await apiPatch(`/orders/${order.id}/participants/${DEMO_USER_ID}`, { items });
      setQuantities((current) => Object.fromEntries(Object.keys(current).map((id) => [id, '0'])));
      if (conPrecio) {
        // Quien ya pagó solo paga la diferencia; las unidades extra quedan apartadas hasta entonces.
        try { await irAPagar(); return; } catch (e) { setError(`Tus unidades quedaron apartadas, pero no se pudo iniciar el pago: ${e.message}`); }
      }
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  // Crea el pago de lo que falta pagar y envía al navegador a Webpay.
  async function irAPagar() {
    const pago = await apiPost('/payments', { order_id: order.id, user_id: DEMO_USER_ID });
    enviarAWebpay(pago.url, pago.token);
  }
  async function pagar() {
    setBusy(true); setError('');
    try { await irAPagar(); } catch (e) { setError(e.message); setBusy(false); }
  }
  async function leave() {
    setBusy(true); setError('');
    try { await apiDelete(`/orders/${order.id}/participants/${DEMO_USER_ID}`); await refresh(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function closeOrder() {
    setBusy(true); setError('');
    try { await apiPatch(`/orders/${order.id}/status`, { user_id: DEMO_USER_ID, status: 'CLOSED' }); await refresh(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  const totalProducts = order.items?.length || 1;
  const totalTarget = order.items?.length ? productProgress.reduce((sum, item) => sum + Number(item.goal_amount), 0) : Number(order.goal_amount || 0);
  const totalCommitted = order.items?.length ? productProgress.reduce((sum, item) => sum + item.committed, 0) : committedLegacy;
  const totalPercent = totalTarget > 0 ? Math.round(totalCommitted / totalTarget * 100) : 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5"/></button>
        <div className="flex-1"><span className="text-xs tracking-wider uppercase font-bold text-[#C0603A]">{comunidad?.name || 'Comunidad'} • Compra colectiva</span><h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">{order.title}</h1></div>
        <div className="hidden sm:flex flex-col items-end gap-1.5"><span className={`text-xs font-bold px-3 py-1 rounded-full ${order.status === 'OPEN' ? 'bg-[#E1EFE6] text-[#2D5A43]' : 'bg-stone-200 text-stone-600'}`}>{order.status === 'OPEN' ? 'Pedido abierto' : order.status}</span>{order.closing_at && <span className="text-xs text-stone-500 flex items-center gap-1"><Calendar className="w-3.5 h-3.5"/>Cierra {new Date(order.closing_at).toLocaleString('es-CL')}</span>}</div>
      </div>
      {aviso && AVISOS_PAGO[aviso.estado] && <div className={`flex items-start gap-3 text-sm rounded-xl p-3 border ${AVISOS_PAGO[aviso.estado][0] === 'ok' ? 'text-[#2D5A43] bg-[#E1EFE6] border-[#2D5A43]/30' : 'text-amber-800 bg-amber-50 border-amber-200'}`}><p className="flex-1">{AVISOS_PAGO[aviso.estado][1]}</p>{onCerrarAviso && <button type="button" onClick={onCerrarAviso} className="p-0.5 rounded hover:bg-black/5" title="Cerrar"><X className="w-4 h-4"/></button>}</div>}
      {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="space-y-5 lg:col-span-2">
          <div className="w-full h-48 sm:h-56 rounded-3xl shadow-sm bg-stone-200 overflow-hidden"><img src={order.items?.[0]?.image_url || 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=1200&q=80'} alt={order.items?.[0]?.product_name || 'Compra colectiva'} className="w-full h-full object-cover"/></div>
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center justify-between"><p className="text-sm font-semibold text-stone-800">{activeParticipants.length} vecinos suman sus pedidos</p><Users className="w-5 h-5 text-stone-400"/></div>
            <div className="flex items-end justify-between"><p className="text-stone-500 text-sm"><span className="font-serif font-bold text-4xl text-stone-900">{formatNumber(totalCommitted)}</span>{' '}/ {formatNumber(totalTarget)} uds.</p><span className="text-sm font-bold text-[#2D5A43]">{totalPercent}%</span></div>
            <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#2D5A43] rounded-full transition-all" style={{ width: `${Math.min(totalPercent, 100)}%` }}/></div>
            <p className="text-sm font-bold text-stone-800">{totalCommitted >= totalTarget ? '¡Meta colectiva alcanzada!' : `Faltan ${formatNumber(totalTarget - totalCommitted)} unidades para completar las metas.`}</p>
            <p className="text-xs text-stone-500 leading-relaxed">Cada producto se compra por lotes completos y tiene una meta independiente. Cada persona paga solo las unidades que se lleva, y las unidades sumadas no pueden superar la meta.</p>
          </div>
          <div className="bg-white p-4 rounded-2xl border border-stone-200/80 shadow-sm flex items-start gap-3"><MapPin className="w-5 h-5 text-[#2D5A43] shrink-0 mt-0.5"/><p className="text-xs text-stone-600 leading-relaxed"><span className="font-semibold text-stone-800">Compra comunitaria</span><br/>{comunidad?.location || 'Punto de entrega por confirmar'}</p></div>
        </div>

        <div className="space-y-5 lg:col-span-3">
          <div className="space-y-3"><div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Productos incluidos</h2><span className="text-xs font-bold text-[#2D5A43]">{totalProducts} {totalProducts === 1 ? 'producto' : 'productos'}</span></div><p className="text-xs text-stone-500">La comunidad debe completar la meta exacta de cada producto.</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {productProgress.map((item) => {
                const percent = Number(item.goal_amount) > 0 ? Math.round(item.committed / Number(item.goal_amount) * 100) : 0;
                return <div key={item.product_id} className="rounded-2xl border border-stone-200/80 bg-white p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2"><div><p className="font-semibold text-sm text-stone-900">{nombreProducto(item)}</p><p className="text-xs text-stone-500">{item.lots != null ? `${item.lots} ${item.lots === 1 ? 'lote' : 'lotes'} de ${formatNumber(item.lot_units)} · ` : ''}{etiquetaUnidad(item.unit)}{item.content_amount != null && ` · ${formatContenido(item.content_amount, item.content_unit)} c/u`}</p></div><span className="text-xs font-bold text-[#2D5A43]">{percent}%</span></div>
                  <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#2D5A43] rounded-full" style={{ width: `${Math.min(percent, 100)}%` }}/></div>
                  <div className="grid grid-cols-3 gap-2 text-xs"><div><span className="text-stone-400 block">Meta</span><strong className="text-stone-800">{formatNumber(item.goal_amount)}</strong></div><div><span className="text-stone-400 block">Sumado</span><strong className="text-stone-800">{formatNumber(item.committed)}</strong></div><div><span className="text-stone-400 block">Faltan</span><strong className="text-stone-800">{formatNumber(item.remaining)}</strong></div></div>
                  {item.unit_price != null && <p className="text-[11px] text-[#2D5A43] font-semibold">{formatCLP(item.unit_price)} por unidad (envío incluido)</p>}
                </div>;
              })}
            </div>
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h2 className="font-serif font-bold text-xl text-stone-900">Tu participación</h2>
            {mine ? <div className="space-y-3"><div className="flex items-center gap-2 text-sm font-semibold text-[#2D5A43]"><CheckCircle2 className="w-5 h-5"/>Ya estás participando en este pedido.</div><div className="bg-stone-50 rounded-xl p-4 space-y-2 text-sm">{mine.item_quantities?.length > 0 ? mine.item_quantities.map((line) => <div key={line.product_id} className="flex justify-between gap-3"><span>{nombreDe(line.product_id)} × {formatNumber(line.quantity)}</span>{precioDe(line.product_id) != null && <strong>{formatCLP(Number(line.quantity) * precioDe(line.product_id))}</strong>}</div>) : <p>{mine.quantity} {order.unit}</p>}{mine.amount_due != null && <div className="flex justify-between gap-3 border-t border-stone-200 pt-2 font-bold"><span>Total a pagar</span><span className="text-[#2D5A43]">{formatCLP(mine.amount_due)}</span></div>}<p className="text-xs text-stone-500">Estado del pago: <strong>{etiquetaPago(mine.payment_status)}</strong></p></div>{pagado && <p className="text-xs text-stone-500">Ya pagaste {formatCLP(mine.amount_paid)}: no puedes retirar tu participación, pero puedes llevar más unidades y pagar solo la diferencia.</p>}
              {extraVigente(mine) && <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 text-xs text-amber-800 space-y-1"><p className="font-semibold">Unidades extra apartadas hasta las {horaLimite(mine.reserved_until)}</p>{mine.pending_items.map((line) => <p key={line.product_id}>{nombreDe(line.product_id)} × {formatNumber(line.quantity)}</p>)}<p>Se suman a tu pedido cuando se apruebe el pago de {formatCLP(mine.pending_amount)}.</p></div>}
              {porPagar(mine) > 0 && order.status === 'OPEN' && <div className="space-y-2"><button disabled={busy} onClick={pagar} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors"><CreditCard className="w-4 h-4"/>{busy ? 'Procesando…' : `Pagar ${formatCLP(porPagar(mine))} con Webpay`}</button>{mine.reserved_until && <p className="text-xs text-stone-500">Tus unidades están apartadas hasta las {horaLimite(mine.reserved_until)}. Si no pagas, se liberan solas.</p>}</div>}
              {order.status === 'OPEN' && order.items?.length > 0 && <div className="space-y-3 border-t border-stone-100 pt-3"><p className="text-xs text-stone-500">{pagado ? '¿Quieres llevar más? Las unidades extra se apartan unos minutos y se suman cuando pagues solo esa diferencia.' : '¿Quieres llevar más? Suma unidades a tu participación sin retirarte. Se agregan a las que ya tienes.'}</p><div className="grid grid-cols-1 sm:grid-cols-2 gap-3">{productProgress.map((item) => campoCantidad(item))}</div><button disabled={busy || productProgress.every((item) => item.remaining <= 0) || productProgress.some(cantidadInvalida) || (conPrecio && totalAPagar <= 0)} onClick={addMore} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors"><Plus className="w-4 h-4"/>{busy ? 'Procesando…' : totalAPagar > 0 ? `Sumar y pagar · +${formatCLP(totalAPagar)}` : 'Sumar y pagar'}</button>{totalAPagar > 0 && mine.amount_due != null && <p className="text-xs text-stone-500">Tu total pasaría de {formatCLP(mine.amount_due)} a <strong>{formatCLP(mine.amount_due + totalAPagar)}</strong>.</p>}</div>}<button disabled={busy || order.status !== 'OPEN' || pagado} onClick={leave} className="w-full border border-stone-300 hover:border-red-400 hover:text-red-600 rounded-xl px-4 py-3 text-sm font-semibold disabled:opacity-50">Retirar mi participación</button></div>
            : order.items?.length ? <><p className="text-xs text-stone-500">Indica cuántas unidades deseas aportar de cada producto. No puedes superar las unidades disponibles.</p><div className="grid grid-cols-1 sm:grid-cols-2 gap-3">{productProgress.map((item) => campoCantidad(item))}</div><button disabled={busy || order.status !== 'OPEN' || productProgress.every((item) => item.remaining <= 0) || productProgress.some(cantidadInvalida) || (conPrecio && totalAPagar <= 0)} onClick={join} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors"><Plus className="w-4 h-4"/>{busy ? 'Procesando…' : totalAPagar > 0 ? `Pagar y sumar mi pedido · ${formatCLP(totalAPagar)}` : 'Sumar mi pedido'}</button>{totalAPagar > 0 && <p className="text-xs text-stone-500">Total a pagar: <strong>{formatCLP(totalAPagar)}</strong>. Pagas con Webpay (entorno de pruebas de Transbank) y tus unidades quedan apartadas unos minutos mientras pagas.</p>}</>
            : <div className="space-y-3"><label className="block text-xs font-semibold text-stone-700">Cantidad a aportar<input type="number" min="0.001" max={remainingLegacy} step="0.001" value={legacyQuantity} onChange={(e) => setLegacyQuantity(e.target.value)} className="block mt-2 bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm w-full"/></label><button disabled={busy || order.status !== 'OPEN' || remainingLegacy <= 0} onClick={join} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white text-sm font-semibold py-3.5 rounded-full"><Plus className="w-4 h-4 inline mr-2"/>Participar</button></div>}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3"><div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Participantes</h2><span className="text-xs font-bold text-[#2D5A43]">{activeParticipants.length} activos</span></div>{participants.length === 0 ? <p className="text-sm text-stone-500">Aún no hay participantes.</p> : <div className="divide-y divide-stone-100">{participants.map((p) => <div key={p.id} className="py-3 text-sm"><div className="flex justify-between gap-3"><span className="font-semibold text-stone-800">{p.user_id === DEMO_USER_ID ? 'Usuario de prueba actual' : `Usuario ${p.user_id.slice(0, 8)}`}</span><span className="text-xs text-stone-500">{p.status === 'WITHDRAWN' ? 'Retirado' : etiquetaPago(p.payment_status)}</span></div>{p.item_quantities?.length ? <ul className="text-xs text-stone-500 mt-1">{p.item_quantities.map((line) => <li key={line.product_id}>{nombreDe(line.product_id)}: {formatNumber(line.quantity)}</li>)}{p.amount_due != null && p.status !== 'WITHDRAWN' && <li className="font-semibold">Monto: {formatCLP(p.amount_due)}</li>}</ul> : <p className="text-xs text-stone-500 mt-1">{p.quantity} {order.unit}</p>}</div>)}</div>}<button disabled={busy || order.status !== 'OPEN'} onClick={closeOrder} className="w-full border border-stone-300 hover:border-[#2D5A43] text-stone-700 rounded-xl px-4 py-3 text-sm font-semibold disabled:opacity-50">Cerrar pedido</button></div>
        </div>
      </div>
    </div>
  );
}
