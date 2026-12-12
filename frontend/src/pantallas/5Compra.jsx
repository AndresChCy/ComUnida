import { useCallback, useEffect, useState } from 'react';
import { ArrowLeft, Plus, Calendar, Users, MapPin, CheckCircle2, CreditCard, Package, Clock } from 'lucide-react';
import { apiGet, apiPost, apiDelete } from '../api';
import { getCurrentUserId } from '../sesion';
import { formatCLP, formatNumber, formatFechaHora, fechaApi, etiquetaUnidad, etiquetaEstadoPedido, nombreProducto, etiquetaPago, holdsUnits } from '../precios';
import { imagenProducto } from '../imagenes';

// Pedido + participantes.
async function cargarPedido(orderId) {
  const [order, participants] = await Promise.all([
    apiGet(`/orders/${orderId}`),
    apiGet(`/orders/${orderId}/participants`),
  ]);
  return { order, participants };
}

// Webpay se paga en el sitio de Transbank: el navegador debe enviarle `token_ws` por POST (formulario).
function enviarAWebpay(url, token) {
  const destino = new URL(url);
  if (!['https:', 'http:'].includes(destino.protocol)) throw new Error('La dirección de pago recibida no es válida.');
  const formulario = document.createElement('form');
  formulario.method = 'POST';
  formulario.action = destino.toString();
  const campo = document.createElement('input');
  campo.type = 'hidden';
  campo.name = 'token_ws';
  campo.value = token;
  formulario.appendChild(campo);
  document.body.appendChild(formulario);
  formulario.submit();
}

export default function Compra({ pedido, comunidad, onVolver }) {
  const currentUserId = getCurrentUserId();
  const [order, setOrder] = useState(pedido);
  const [participants, setParticipants] = useState([]);
  const [quantities, setQuantities] = useState({});
  const [legacyQuantity, setLegacyQuantity] = useState('1');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const aplicar = useCallback(({ order: fresh, participants: people }) => {
    setOrder(fresh);
    setParticipants(people);
    setQuantities((current) => {
      const next = { ...current };
      (fresh.items || []).forEach((item) => {
        if (next[item.product_id] === undefined) next[item.product_id] = '0';
      });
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

  // Quienes ocupan unidades (cuentan para la meta) y mi participación, aunque su reserva ya haya vencido.
  const activeParticipants = participants.filter(holdsUnits);
  const mine = participants.find((p) => p.user_id === currentUserId && p.status === 'ACTIVE');
  const reservaVencida = !!mine && !holdsUnits(mine);

  const nombreDe = (productId) => nombreProducto((order.items || []).find((i) => i.product_id === productId) || { product_id: productId });
  const precioDe = (productId) => (order.items || []).find((i) => i.product_id === productId)?.unit_price ?? null;
  const conPrecio = (order.items || []).some((item) => item.unit_price != null);

  const cantidadTexto = (item) => String(quantities[item.product_id] ?? '0');
  const cantidadInvalida = (item) => {
    const q = cantidadTexto(item);
    if (item.unit_price == null || q === '') return false;
    return !/^\d+$/.test(q) || Number(q) > item.remaining;
  };

  function cambiarCantidad(item, crudo) {
    if (item.unit_price != null && !/^\d*$/.test(crudo)) return;
    let valor = item.unit_price != null ? crudo.replace(/^0+(?=\d)/, '') : crudo;
    if (item.unit_price != null && valor !== '' && Number(valor) > item.remaining) valor = String(item.remaining);
    setQuantities((current) => ({ ...current, [item.product_id]: valor }));
  }

  const pagosPendientes = activeParticipants.filter((p) => p.payment_status !== 'CAPTURED').length;
  const pagado = !!mine && ['AUTHORIZED', 'CAPTURED'].includes(mine.payment_status);
  const hayPagos = pagado || (mine?.amount_paid ?? 0) > 0; // una participación con pagos no puede retirarse
  const faltaPagar = mine?.amount_due != null ? Math.max(mine.amount_due - (mine.amount_paid ?? 0), 0) : 0;
  const puedePagar = !!mine && order.status === 'OPEN' && !reservaVencida && faltaPagar > 0 && mine.payment_status !== 'CAPTURED';

  const totalAPagar = (order.items || []).reduce((sum, item) => sum + (item.unit_price != null && /^\d+$/.test(String(quantities[item.product_id] ?? '')) ? Number(quantities[item.product_id]) * item.unit_price : 0), 0);
  const committedLegacy = activeParticipants.reduce((sum, p) => sum + Number(p.quantity), 0);
  const remainingLegacy = Math.max(Number(order.goal_amount) - committedLegacy, 0);

  const productProgress = (order.items || []).map((item) => {
    const committed = activeParticipants.reduce((sum, participant) => sum + (participant.item_quantities || [])
      .filter((line) => line.product_id === item.product_id).reduce((subtotal, line) => subtotal + Number(line.quantity), 0), 0);
    return { ...item, committed, remaining: Math.max(Number(item.goal_amount) - committed, 0) };
  });

  // Ejecuta una acción con el indicador de «procesando» y el manejo de errores común.
  async function ejecutar(accion) {
    setBusy(true);
    setError('');
    try {
      await accion();
    } catch (e) {
      setError(e.message);
      // Si el estado cambió en el servidor (409: meta superada, pedido cerrado…), se muestra lo vigente.
      if (e.status === 409) await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  const unirse = () => ejecutar(async () => {
    if (productProgress.some(cantidadInvalida)) throw new Error('Las cantidades deben ser números enteros y no superar las unidades disponibles.');
    const items = (order.items || []).map((item) => ({ product_id: item.product_id, quantity: quantities[item.product_id] || '0' })).filter((line) => Number(line.quantity) > 0);
    if (order.items?.length && !items.length) throw new Error('Ingresa una cantidad para al menos un producto.');
    // La persona que participa sale del token: no se envía `user_id`.
    await apiPost(`/orders/${order.id}/participants`, order.items?.length ? { items } : { quantity: legacyQuantity });
    setQuantities((current) => Object.fromEntries(Object.keys(current).map((id) => [id, '0'])));
    await refresh();
  });

  const retirarse = () => ejecutar(async () => {
    await apiDelete(`/orders/${order.id}/participants/${currentUserId}`);
    await refresh();
  });

  // POST /payments → { url, token }. Luego el navegador va a Webpay y Transbank vuelve al gateway, que redirige
  // a este frontend con ?pago=…&pedido=… (lo lee App.jsx). Si la reserva venció o no hay nada que pagar: 409.
  const pagar = () => ejecutar(async () => {
    const pago = await apiPost('/payments', { order_id: order.id });
    enviarAWebpay(pago.url, pago.token);
  });

  const campoCantidad = (item) => (
    <label key={item.product_id} className="block text-xs font-semibold text-stone-700">
      {nombreProducto(item)}
      <span className="block text-[11px] font-normal text-stone-500 mt-1">
        Disponibles: {formatNumber(item.remaining)} {etiquetaUnidad(item.unit)}{item.unit_price != null && ` · ${formatCLP(item.unit_price)} c/u`}
      </span>
      <input
        type="number"
        inputMode={item.unit_price != null ? 'numeric' : 'decimal'}
        onKeyDown={(e) => { if (item.unit_price != null && ['.', ',', 'e', 'E', '+', '-'].includes(e.key)) e.preventDefault(); }}
        min="0"
        max={item.remaining}
        step={item.unit_price != null ? 1 : 0.001}
        disabled={item.remaining <= 0}
        value={quantities[item.product_id] ?? '0'}
        onChange={(e) => cambiarCantidad(item, e.target.value)}
        className="mt-2 w-full disabled:opacity-50 bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0]"
      />
    </label>
  );

  const totalProducts = order.items?.length || 1;
  const totalTarget = order.items?.length ? productProgress.reduce((sum, item) => sum + Number(item.goal_amount), 0) : Number(order.goal_amount || 0);
  const totalCommitted = order.items?.length ? productProgress.reduce((sum, item) => sum + item.committed, 0) : committedLegacy;
  const totalPercent = totalTarget > 0 ? Math.round((totalCommitted / totalTarget) * 100) : 0;

  const imagenPedido = imagenProducto(order.items?.[0]?.product_name);
  const reservaHasta = fechaApi(mine?.reserved_until);
  const cierre = formatFechaHora(order.closing_at);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5" /></button>
        <div className="flex-1"><span className="text-xs tracking-wider uppercase font-bold text-[#C0603A]">{comunidad?.name || 'Comunidad'} • Compra colectiva</span><h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">{order.title}</h1></div>
        <div className="hidden sm:flex flex-col items-end gap-1.5">
          <span className={`text-xs font-bold px-3 py-1 rounded-full ${order.status === 'OPEN' ? 'bg-[#E1E2FA] text-[#535BE0]' : 'bg-stone-200 text-stone-600'}`}>{order.status === 'OPEN' ? 'Pedido abierto' : etiquetaEstadoPedido(order.status)}</span>
          {cierre && <span className="text-xs text-stone-500 flex items-center gap-1"><Calendar className="w-3.5 h-3.5" />Cierra {cierre}</span>}
        </div>
      </div>
      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="space-y-5 lg:col-span-2">
          {imagenPedido ? (
            <div className="w-full h-48 sm:h-56 rounded-3xl shadow-sm bg-white overflow-hidden"><img src={imagenPedido} alt={order.items?.[0]?.product_name || 'Compra colectiva'} className="w-full h-full object-contain" /></div>
          ) : (
            <div className="w-full h-48 sm:h-56 rounded-3xl shadow-sm bg-[#E1E2FA] flex items-center justify-center"><Package className="w-12 h-12 text-[#535BE0]/50" /></div>
          )}
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center justify-between"><p className="text-sm font-semibold text-stone-800">{activeParticipants.length} vecinos suman sus pedidos</p><Users className="w-5 h-5 text-stone-400" /></div>
            <div className="flex items-end justify-between"><p className="text-stone-500 text-sm"><span className="font-serif font-bold text-4xl text-stone-900">{formatNumber(totalCommitted)}</span>{' '}/ {formatNumber(totalTarget)} uds.</p><span className="text-sm font-bold text-[#535BE0]">{totalPercent}%</span></div>
            <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#535BE0] rounded-full transition-all" style={{ width: `${Math.min(totalPercent, 100)}%` }} /></div>
            <p className="text-sm font-bold text-stone-800">{order.status === 'CLOSED' ? '¡Meta alcanzada y todo pagado! El pedido está cerrado.' : totalCommitted >= totalTarget ? '¡Meta colectiva alcanzada!' : `Faltan ${formatNumber(totalTarget - totalCommitted)} unidades para completar las metas.`}</p>
            {order.status === 'OPEN' && totalCommitted >= totalTarget && pagosPendientes > 0 && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">La meta está completa y ya nadie más puede sumarse. El pedido se cerrará cuando {pagosPendientes === 1 ? 'falte 1 persona por pagar' : `las ${pagosPendientes} personas que faltan terminen de pagar`}.</p>}
            <p className="text-xs text-stone-500 leading-relaxed">Cada producto se compra por lotes completos y tiene una meta independiente. Cada persona paga solo las unidades que se lleve, y las unidades sumadas no pueden superar la meta.</p>
          </div>
          <div className="bg-white p-4 rounded-2xl border border-stone-200/80 shadow-sm flex items-start gap-3"><MapPin className="w-5 h-5 text-[#535BE0] shrink-0 mt-0.5" /><p className="text-xs text-stone-600 leading-relaxed"><span className="font-semibold text-stone-800">Compra comunitaria</span><br />{comunidad?.location || 'Punto de entrega por confirmar'}</p></div>
        </div>

        <div className="space-y-5 lg:col-span-3">
          <div className="space-y-3">
            <div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Productos incluidos</h2><span className="text-xs font-bold text-[#535BE0]">{totalProducts} {totalProducts === 1 ? 'producto' : 'productos'}</span></div>
            <p className="text-xs text-stone-500">La comunidad debe completar la meta exacta de cada producto.</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {productProgress.map((item) => {
                const percent = Number(item.goal_amount) > 0 ? Math.round((item.committed / Number(item.goal_amount)) * 100) : 0;
                return (
                  <div key={item.product_id} className="rounded-2xl border border-stone-200/80 bg-white p-4 space-y-3">
                    <div className="flex items-start justify-between gap-2"><div><p className="font-semibold text-sm text-stone-900">{nombreProducto(item)}</p><p className="text-xs text-stone-500">{etiquetaUnidad(item.unit)}</p></div><span className="text-xs font-bold text-[#535BE0]">{percent}%</span></div>
                    <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#535BE0] rounded-full" style={{ width: `${Math.min(percent, 100)}%` }} /></div>
                    <div className="grid grid-cols-3 gap-2 text-xs"><div><span className="text-stone-400 block">Meta</span><strong className="text-stone-800">{formatNumber(item.goal_amount)}</strong></div><div><span className="text-stone-400 block">Sumado</span><strong className="text-stone-800">{formatNumber(item.committed)}</strong></div><div><span className="text-stone-400 block">Faltan</span><strong className="text-stone-800">{formatNumber(item.remaining)}</strong></div></div>
                    {item.unit_price != null ? <p className="text-[11px] text-[#535BE0] font-semibold">{formatCLP(item.unit_price)} por unidad (envío incluido)</p> : <p className="text-[11px] text-amber-700 font-semibold">Sin precio: este producto no se puede pagar.</p>}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h2 className="font-serif font-bold text-xl text-stone-900">Tu participación</h2>
            {mine ? (
              <div className="space-y-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#535BE0]"><CheckCircle2 className="w-5 h-5" />Ya estás participando en este pedido.</div>
                <div className="bg-stone-50 rounded-xl p-4 space-y-2 text-sm">
                  {mine.item_quantities?.length > 0 ? mine.item_quantities.map((line) => (
                    <div key={line.product_id} className="flex justify-between gap-3"><span>{nombreDe(line.product_id)} × {formatNumber(line.quantity)}</span>{precioDe(line.product_id) != null && <strong>{formatCLP(Number(line.quantity) * precioDe(line.product_id))}</strong>}</div>
                  )) : <p>{formatNumber(mine.quantity)} {etiquetaUnidad(order.unit)}</p>}
                  {mine.amount_due != null && <div className="flex justify-between gap-3 border-t border-stone-200 pt-2 font-bold"><span>Total a pagar</span><span className="text-[#535BE0]">{formatCLP(mine.amount_due)}</span></div>}
                  {(mine.amount_paid ?? 0) > 0 && <div className="flex justify-between gap-3 text-xs text-stone-600"><span>Ya pagado</span><span>{formatCLP(mine.amount_paid)}</span></div>}
                  <p className="text-xs text-stone-500">Estado del pago: <strong>{etiquetaPago(mine.payment_status)}</strong></p>
                  {reservaHasta && mine.payment_status === 'PENDING' && !reservaVencida && <p className="text-xs text-stone-500 flex items-center gap-1"><Clock className="w-3.5 h-3.5" />Tus unidades están apartadas hasta las {reservaHasta.toLocaleTimeString('es-CL', { hour: '2-digit', minute: '2-digit' })}.</p>}
                </div>

                {reservaVencida && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">Tu reserva venció y tus unidades ya no están apartadas. Sal de la compra y vuelve a sumarte para pagar.</p>}
                {mine.amount_due == null && <p className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">Este pedido no tiene precio, así que no se puede pagar.</p>}

                {puedePagar && (
                  <button disabled={busy} onClick={pagar} className="w-full bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"><CreditCard className="w-4 h-4" />{busy ? 'Redirigiendo a Webpay…' : `Pagar con Webpay · ${formatCLP(faltaPagar)}`}</button>
                )}
                {pagado && <p className="text-xs text-stone-500">Ya pagaste: no puedes salirte de la compra ni cambiar tu participación.</p>}
                {!hayPagos && order.status === 'OPEN' && <p className="text-xs text-stone-500">¿Quieres cambiar tus cantidades? Sal de la compra y vuelve a sumarte (solo antes de pagar).</p>}
                <button disabled={busy || order.status !== 'OPEN' || hayPagos} onClick={retirarse} className="w-full border border-stone-300 hover:border-red-400 hover:text-red-600 rounded-full px-4 py-3 text-sm font-semibold disabled:opacity-50 cursor-pointer">Salirme de esta compra</button>
              </div>
            ) : order.items?.length ? (
              <>
                <p className="text-xs text-stone-500">Indica cuántas unidades deseas aportar de cada producto. No puedes superar las unidades disponibles.</p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">{productProgress.map((item) => campoCantidad(item))}</div>
                <button disabled={busy || order.status !== 'OPEN' || productProgress.every((item) => item.remaining <= 0) || productProgress.some(cantidadInvalida) || (conPrecio && totalAPagar <= 0)} onClick={unirse} className="w-full bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"><Plus className="w-4 h-4" />{busy ? 'Procesando…' : totalAPagar > 0 ? `Sumar mi pedido · ${formatCLP(totalAPagar)}` : 'Sumar mi pedido'}</button>
                {totalAPagar > 0 && <p className="text-xs text-stone-500">Total a pagar: <strong>{formatCLP(totalAPagar)}</strong>. Después de sumarte podrás pagar con Webpay.</p>}
              </>
            ) : (
              <div className="space-y-3">
                <label className="block text-xs font-semibold text-stone-700">Cantidad a aportar<input type="number" min="0.001" max={remainingLegacy} step="0.001" value={legacyQuantity} onChange={(e) => setLegacyQuantity(e.target.value)} className="block mt-2 bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm w-full" /></label>
                <button disabled={busy || order.status !== 'OPEN' || remainingLegacy <= 0} onClick={unirse} className="w-full bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white text-sm font-semibold py-3.5 rounded-full cursor-pointer"><Plus className="w-4 h-4 inline mr-2" />Participar</button>
              </div>
            )}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3">
            <div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Participantes</h2><span className="text-xs font-bold text-[#535BE0]">{activeParticipants.length} activos</span></div>
            {participants.length === 0 ? <p className="text-sm text-stone-500">Aún no hay participantes.</p> : (
              <div className="divide-y divide-stone-100">
                {participants.map((p) => (
                  <div key={p.id} className="py-3 text-sm">
                    <div className="flex justify-between gap-3"><span className="font-semibold text-stone-800">{p.user_id === currentUserId ? 'Tú (Sesión actual)' : `Vecino ${p.user_id.slice(0, 8)}`}</span><span className="text-xs text-stone-500">{p.status === 'WITHDRAWN' ? 'Retirado' : etiquetaPago(p.payment_status)}</span></div>
                    {p.item_quantities?.length ? (
                      <ul className="text-xs text-stone-500 mt-1">
                        {p.item_quantities.map((line) => <li key={line.product_id}>{nombreDe(line.product_id)}: {formatNumber(line.quantity)}</li>)}
                        {p.amount_due != null && p.status !== 'WITHDRAWN' && <li className="font-semibold">Monto: {formatCLP(p.amount_due)}</li>}
                      </ul>
                    ) : <p className="text-xs text-stone-500 mt-1">{formatNumber(p.quantity)} {etiquetaUnidad(order.unit)}</p>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
