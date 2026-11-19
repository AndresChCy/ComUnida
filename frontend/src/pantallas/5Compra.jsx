import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Plus, Calendar, Users, MapPin, CheckCircle2 } from 'lucide-react';
import { apiGet, apiPost, apiDelete, apiPatch, DEMO_USER_ID } from '../api';
import { buscarProductoDemo } from '../catalogoDemo';

export default function Compra({ pedido, comunidad, onVolver }) {
  const [order, setOrder] = useState(pedido);
  const [participants, setParticipants] = useState([]);
  const [quantities, setQuantities] = useState({});
  const [legacyQuantity, setLegacyQuantity] = useState('1');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function refresh() {
    const [fresh, people] = await Promise.all([
      apiGet(`/orders/${pedido.id}`),
      apiGet(`/orders/${pedido.id}/participants`),
    ]);
    setOrder(fresh); setParticipants(people);
    setQuantities((current) => {
      const next = { ...current };
      (fresh.items || []).forEach((item) => { if (next[item.product_id] === undefined) next[item.product_id] = '1'; });
      return next;
    });
  }
  useEffect(() => { refresh().catch((e) => setError(e.message)); }, [pedido.id]);

  const mine = participants.find((p) => p.user_id === DEMO_USER_ID && p.status === 'ACTIVE');
  const activeParticipants = participants.filter((p) => p.status === 'ACTIVE');
  const committedLegacy = activeParticipants.reduce((sum, p) => sum + Number(p.quantity), 0);
  const remainingLegacy = Math.max(Number(order.goal_amount) - committedLegacy, 0);
  const productProgress = useMemo(() => (order.items || []).map((item) => {
    const committed = activeParticipants.reduce((sum, participant) => sum + (participant.item_quantities || [])
      .filter((line) => line.product_id === item.product_id).reduce((subtotal, line) => subtotal + Number(line.quantity), 0), 0);
    return { ...item, committed, remaining: Math.max(Number(item.goal_amount) - committed, 0) };
  }), [order.items, participants]);

  async function join() {
    setBusy(true); setError('');
    try {
      const body = order.items?.length
        ? { user_id: DEMO_USER_ID, items: order.items.map((item) => ({ product_id: item.product_id, quantity: quantities[item.product_id] || '0' })).filter((line) => Number(line.quantity) > 0) }
        : { user_id: DEMO_USER_ID, quantity: legacyQuantity };
      if (order.items?.length && !body.items.length) throw new Error('Ingresa una cantidad para al menos un producto.');
      await apiPost(`/orders/${order.id}/participants`, body);
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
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

  const formatNumber = (value) => Number(value || 0).toLocaleString('es-CL', { maximumFractionDigits: 3 });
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
      {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="space-y-5 lg:col-span-2">
          <div className="w-full h-48 sm:h-56 rounded-3xl shadow-sm bg-stone-200 overflow-hidden"><img src="https://images.unsplash.com/photo-1586201375761-83865001e31c?w=1200&q=80" alt="Compra colectiva" className="w-full h-full object-cover"/></div>
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center justify-between"><p className="text-sm font-semibold text-stone-800">{activeParticipants.length} vecinos suman sus pedidos</p><Users className="w-5 h-5 text-stone-400"/></div>
            <div className="flex items-end justify-between"><p className="text-stone-500 text-sm"><span className="font-serif font-bold text-4xl text-stone-900">{formatNumber(totalCommitted)}</span>{' '}/ {formatNumber(totalTarget)} uds.</p><span className="text-sm font-bold text-[#2D5A43]">{totalPercent}%</span></div>
            <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#2D5A43] rounded-full transition-all" style={{ width: `${Math.min(totalPercent, 100)}%` }}/></div>
            <p className="text-sm font-bold text-stone-800">{totalCommitted >= totalTarget ? '¡Meta colectiva alcanzada!' : `Faltan ${formatNumber(totalTarget - totalCommitted)} unidades para completar las metas.`}</p>
            <p className="text-xs text-stone-500 leading-relaxed">Cada producto tiene una meta independiente. Las cantidades comprometidas se acumulan entre los integrantes y no pueden superar la meta establecida.</p>
          </div>
          <div className="bg-white p-4 rounded-2xl border border-stone-200/80 shadow-sm flex items-start gap-3"><MapPin className="w-5 h-5 text-[#2D5A43] shrink-0 mt-0.5"/><p className="text-xs text-stone-600 leading-relaxed"><span className="font-semibold text-stone-800">Compra comunitaria</span><br/>{comunidad?.location || 'Punto de entrega por confirmar'}</p></div>
        </div>

        <div className="space-y-5 lg:col-span-3">
          <div className="space-y-3"><div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Productos incluidos</h2><span className="text-xs font-bold text-[#2D5A43]">{totalProducts} {totalProducts === 1 ? 'producto' : 'productos'}</span></div><p className="text-xs text-stone-500">La comunidad debe completar la meta exacta de cada producto.</p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {productProgress.map((item) => {
                const product = buscarProductoDemo(item.product_id);
                const percent = Number(item.goal_amount) > 0 ? Math.round(item.committed / Number(item.goal_amount) * 100) : 0;
                return <div key={item.product_id} className="rounded-2xl border border-stone-200/80 bg-white p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2"><div><p className="font-semibold text-sm text-stone-900">{product.nombre}</p><p className="text-xs text-stone-500">{product.marca} · {item.unit}</p></div><span className="text-xs font-bold text-[#2D5A43]">{percent}%</span></div>
                  <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden"><div className="h-full bg-[#2D5A43] rounded-full" style={{ width: `${Math.min(percent, 100)}%` }}/></div>
                  <div className="grid grid-cols-3 gap-2 text-xs"><div><span className="text-stone-400 block">Meta</span><strong className="text-stone-800">{formatNumber(item.goal_amount)}</strong></div><div><span className="text-stone-400 block">Sumado</span><strong className="text-stone-800">{formatNumber(item.committed)}</strong></div><div><span className="text-stone-400 block">Faltan</span><strong className="text-stone-800">{formatNumber(item.remaining)}</strong></div></div>
                  {product.precioReferencial != null && <p className="text-[11px] text-stone-400">Precio ficticio referencial: ${product.precioReferencial.toLocaleString('es-CL')} / {item.unit}</p>}
                </div>;
              })}
            </div>
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h2 className="font-serif font-bold text-xl text-stone-900">Tu participación</h2>
            {mine ? <div className="space-y-3"><div className="flex items-center gap-2 text-sm font-semibold text-[#2D5A43]"><CheckCircle2 className="w-5 h-5"/>Ya estás participando en este pedido.</div><div className="bg-stone-50 rounded-xl p-4 space-y-2 text-sm">{mine.item_quantities?.length > 0 ? mine.item_quantities.map((line) => <div key={line.product_id} className="flex justify-between gap-3"><span>{buscarProductoDemo(line.product_id).nombre}</span><strong>{line.quantity}</strong></div>) : <p>{mine.quantity} {order.unit}</p>}</div><button disabled={busy || order.status !== 'OPEN'} onClick={leave} className="w-full border border-stone-300 hover:border-red-400 hover:text-red-600 rounded-xl px-4 py-3 text-sm font-semibold disabled:opacity-50">Retirar mi participación</button></div>
            : order.items?.length ? <><p className="text-xs text-stone-500">Indica cuántas unidades deseas aportar de cada producto. No puedes superar las unidades disponibles.</p><div className="grid grid-cols-1 sm:grid-cols-2 gap-3">{productProgress.map((item) => <label key={item.product_id} className="block text-xs font-semibold text-stone-700">{buscarProductoDemo(item.product_id).nombre}<span className="block text-[11px] font-normal text-stone-500 mt-1">Disponibles: {formatNumber(item.remaining)} {item.unit}</span><input type="number" min="0" max={item.remaining} step="0.001" value={quantities[item.product_id] ?? '0'} onChange={(e) => setQuantities((current) => ({ ...current, [item.product_id]: e.target.value }))} className="mt-2 w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43]"/></label>)}</div><button disabled={busy || order.status !== 'OPEN' || productProgress.every((item) => item.remaining <= 0)} onClick={join} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors"><Plus className="w-4 h-4"/>{busy ? 'Procesando…' : 'Sumar mi pedido'}</button></>
            : <div className="space-y-3"><label className="block text-xs font-semibold text-stone-700">Cantidad a aportar<input type="number" min="0.001" max={remainingLegacy} step="0.001" value={legacyQuantity} onChange={(e) => setLegacyQuantity(e.target.value)} className="block mt-2 bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm w-full"/></label><button disabled={busy || order.status !== 'OPEN' || remainingLegacy <= 0} onClick={join} className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white text-sm font-semibold py-3.5 rounded-full"><Plus className="w-4 h-4 inline mr-2"/>Participar</button></div>}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3"><div className="flex items-center justify-between"><h2 className="font-serif font-bold text-xl text-stone-900">Participantes</h2><span className="text-xs font-bold text-[#2D5A43]">{activeParticipants.length} activos</span></div>{participants.length === 0 ? <p className="text-sm text-stone-500">Aún no hay participantes.</p> : <div className="divide-y divide-stone-100">{participants.map((p) => <div key={p.id} className="py-3 text-sm"><div className="flex justify-between gap-3"><span className="font-semibold text-stone-800">{p.user_id === DEMO_USER_ID ? 'Usuario de prueba actual' : `Usuario ${p.user_id.slice(0, 8)}`}</span><span className="text-xs text-stone-500">{p.status}</span></div>{p.item_quantities?.length ? <ul className="text-xs text-stone-500 mt-1">{p.item_quantities.map((line) => <li key={line.product_id}>{buscarProductoDemo(line.product_id).nombre}: {line.quantity}</li>)}</ul> : <p className="text-xs text-stone-500 mt-1">{p.quantity} {order.unit}</p>}</div>)}</div>}<button disabled={busy || order.status !== 'OPEN'} onClick={closeOrder} className="w-full border border-stone-300 hover:border-[#2D5A43] text-stone-700 rounded-xl px-4 py-3 text-sm font-semibold disabled:opacity-50">Cerrar pedido</button></div>
        </div>
      </div>
    </div>
  );
}
