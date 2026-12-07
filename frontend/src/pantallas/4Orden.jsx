import { useEffect, useState } from 'react';
import { ArrowLeft, Package, ShoppingBag } from 'lucide-react';
import { apiGet, apiPost, DEMO_USER_ID } from '../api';
import { useCatalogo } from '../catalogo';
import { etiquetaUnidad, formatCLP, formatContenido, formatNumber } from '../precios';

const LOTES_MAX = 10000;
const lotesValidos = (valor) => /^\d+$/.test(String(valor)) && Number(valor) >= 1 && Number(valor) <= LOTES_MAX;

export default function Orden({ comunidad, onVolver, onCreado }) {
  const [comunidades, setComunidades] = useState([]);
  const [modo, setModo] = useState(comunidad ? 'pedido' : 'comunidad');
  const [communityId, setCommunityId] = useState(comunidad?.id || '');
  const [name, setName] = useState('');
  const [location, setLocation] = useState('Concepción');
  const [description, setDescription] = useState('');
  const [title, setTitle] = useState('');
  const [closing, setClosing] = useState('');
  const { productos: catalogo, cargando: cargandoCatalogo, error: errorCatalogo } = useCatalogo();
  // Solo se pueden pedir productos que tengan al menos un lote disponible.
  const productos = catalogo.filter((p) => p.lots.length > 0);
  const categorias = [...new Set(productos.map((p) => p.category))];
  // null = el usuario aún no editó las líneas: se parte con el primer producto del catálogo.
  const [lineasEditadas, setLineasEditadas] = useState(null);
  const [cotizacionPedida, setCotizacionPedida] = useState(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiGet('/communities/').then((list) => {
      setComunidades(list);
      if (list.length) setCommunityId((actual) => actual || list[0].id);
    }).catch((e) => setError(e.message));
  }, []);

  const items = lineasEditadas ?? (productos.length ? [{ product_id: productos[0].id, lot_id: productos[0].lots[0].id, lots: '1' }] : []);

  // Un pedido de un solo producto se llama como ese producto.
  const tituloAutomatico = items.length === 1 ? (productos.find((p) => p.id === items[0].product_id)?.name ?? null) : null;

  function updateItem(index, patch) {
    setLineasEditadas(items.map((item, i) => i === index ? { ...item, ...patch } : item));
  }

  // Cotización: el servidor calcula el costo (mismo cálculo que al crear el pedido).
  const lineasListas = items.length > 0 && items.every((item) => item.product_id && lotesValidos(item.lots));
  const claveCotizacion = lineasListas ? JSON.stringify(items.map(({ product_id, lot_id, lots }) => [product_id, lot_id, Number(lots)])) : '';
  useEffect(() => {
    if (!claveCotizacion) return undefined;
    let activo = true;
    const espera = setTimeout(() => {
      apiPost('/orders/quote', { items: JSON.parse(claveCotizacion).map(([product_id, lot_id, lots]) => ({ product_id, lot_id, lots })) })
        .then((data) => { if (activo) setCotizacionPedida({ clave: claveCotizacion, data, error: '' }); })
        .catch((e) => { if (activo) setCotizacionPedida({ clave: claveCotizacion, data: null, error: e.message }); });
    }, 300);
    return () => { activo = false; clearTimeout(espera); };
  }, [claveCotizacion]);
  const cotizacionActual = cotizacionPedida?.clave === claveCotizacion ? cotizacionPedida : null;
  const cotizacion = cotizacionActual?.data ?? null;
  const errorCotizacion = cotizacionActual?.error ?? '';

  async function submit(e) {
    e.preventDefault(); setError(''); setSaving(true);
    try {
      if (modo === 'comunidad') {
        await apiPost('/communities/', { name, location, description: description || null, created_by: DEMO_USER_ID });
        onVolver();
        return;
      }
      if (!lineasListas) {
        throw new Error('Selecciona un producto y una cantidad entera de lotes (1 o más) para cada línea.');
      }
      const body = {
        community_id: communityId, created_by: DEMO_USER_ID,
        title: tituloAutomatico ?? (title.trim() || `Pedido de ${items.length} productos`),
        description: description || null,
        // El precio, las unidades por lote y la unidad los pone el servidor según el catálogo.
        items: items.map(({ product_id, lot_id, lots }) => ({ product_id, lot_id, lots: Number(lots) })),
        ...(closing ? { closing_at: new Date(closing).toISOString() } : {}),
      };
      const order = await apiPost('/orders', body);
      onCreado(order);
    } catch (e) { setError(e.message); }
    finally { setSaving(false); }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5"/></button>
        <div><span className="text-xs tracking-wider uppercase font-bold text-[#2D5A43]">{comunidad?.name || 'COMUNIDAD'} • {modo === 'comunidad' ? 'NUEVA COMUNIDAD' : 'PEDIDO COMUNITARIO'}</span><h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">{modo === 'comunidad' ? 'Crear una comunidad' : 'Juntar compras al por mayor'}</h1></div>
      </div>

      {!comunidad && <div className="flex gap-2">
        <button type="button" onClick={() => setModo('comunidad')} className={`text-xs px-4 py-2.5 rounded-xl font-semibold transition-colors ${modo === 'comunidad' ? 'bg-[#2D5A43] text-white' : 'bg-white border border-stone-200 text-stone-600'}`}>Nueva comunidad</button>
        <button type="button" onClick={() => setModo('pedido')} className={`text-xs px-4 py-2.5 rounded-xl font-semibold transition-colors ${modo === 'pedido' ? 'bg-[#2D5A43] text-white' : 'bg-white border border-stone-200 text-stone-600'}`}>Nuevo pedido</button>
      </div>}

      <form onSubmit={submit} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-5 lg:col-span-1">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">{modo === 'comunidad' ? 'Información de la comunidad' : 'Información general'}</h3>
            {modo === 'comunidad' ? <>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Nombre de la comunidad *</span><input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Ej. Comunidad Los Aromos" className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white"/></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Ubicación *</span><input required value={location} onChange={(e) => setLocation(e.target.value)} className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white"/></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Descripción</span><textarea value={description} onChange={(e) => setDescription(e.target.value)} rows="4" className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white resize-none"/></label>
            </> : <>
              {!comunidad && <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Comunidad *</span><select required value={communityId} onChange={(e) => setCommunityId(e.target.value)} className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm">{comunidades.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Nombre del pedido comunitario *</span><input value={tituloAutomatico ?? title} readOnly={tituloAutomatico != null} onChange={(e) => setTitle(e.target.value)} placeholder="Ej. Despensa compartida" className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white read-only:text-stone-500"/><span className="block text-[11px] text-stone-400">El pedido se llama como el producto elegido.</span></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Descripción</span><textarea value={description} onChange={(e) => setDescription(e.target.value)} rows="4" placeholder="Detalles del pedido o proveedor..." className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white resize-none"/></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Fecha y hora límite (opcional)</span><input type="datetime-local" value={closing} onChange={(e) => setClosing(e.target.value)} className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm"/><span className="block text-[11px] text-stone-400">Si la dejas vacía, el pedido cierra al cumplirse la duración máxima permitida.</span></label>
            </>}
          </div>
        </div>

        {modo === 'pedido' && <div className="space-y-5 lg:col-span-2 flex flex-col">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex justify-between items-center border-b border-stone-100 pb-3"><div className="flex items-center gap-2"><Package className="w-5 h-5 text-[#2D5A43]"/><h3 className="font-serif font-bold text-lg text-stone-900">Producto del pedido</h3></div></div>
            {cargandoCatalogo && <p className="text-sm text-stone-500">Cargando catálogo…</p>}
            {errorCatalogo && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">No se pudo cargar el catálogo: {errorCatalogo}</p>}
            {!cargandoCatalogo && !errorCatalogo && productos.length === 0 && <p className="text-sm text-stone-500">El catálogo no tiene productos disponibles.</p>}
            <p className="text-xs text-stone-500">Cada pedido es de un solo producto, para llegar más fácil a la meta. Se compra por lotes completos: elige cuántos lotes quiere comprar la comunidad y sus unidades se reparten entre quienes participen.</p>
            <div className="grid grid-cols-1 gap-4">
              {items.map((item, index) => {
                const product = productos.find((p) => p.id === item.product_id);
                const lote = product?.lots.find((l) => l.id === item.lot_id) ?? product?.lots[0];
                const unidadesTotales = lote && lotesValidos(item.lots) ? Number(item.lots) * lote.units : null;
                const contenido = product ? formatContenido(product.content_amount, product.content_unit) : null;
                return <div key={item.product_id} className="bg-stone-50 p-4 rounded-xl border border-stone-200/80 space-y-3 relative">
                  {product?.image_url && <img src={product.image_url} alt={product.name} className="w-full h-40 object-cover rounded-xl"/>}
                  <div className="pr-6"><span className="text-[10px] text-stone-400 font-semibold uppercase block">Producto</span><select value={item.product_id} onChange={(e) => updateItem(index, { product_id: e.target.value, lot_id: productos.find((p) => p.id === e.target.value).lots[0].id })} className="w-full mt-1 font-bold text-stone-800 text-sm bg-transparent border-b border-stone-300 pb-2 focus:outline-none focus:border-[#2D5A43]">{categorias.map((categoria) => <optgroup key={categoria} label={categoria}>{productos.filter((p) => p.category === categoria && (p.id === item.product_id || !items.some((line) => line.product_id === p.id))).map((p) => <option key={p.id} value={p.id}>{p.name}{p.presentation ? ` · ${p.presentation}` : ''}</option>)}</optgroup>)}</select></div>
                  {product && lote && <div className="text-[11px] text-stone-500 space-y-1">
                    {product.description && <p>{product.description}</p>}
                    <p>{product.brand ? `${product.brand} · ` : ''}{product.presentation || 'Unidad'}{contenido && <> · <strong className="text-stone-700">{contenido} por unidad</strong></>}</p>
                    {product.lots.length > 1 && <label className="block"><span className="text-[10px] text-stone-400 block">Lote</span><select value={lote.id} onChange={(e) => updateItem(index, { lot_id: e.target.value })} className="w-full bg-transparent border-b border-stone-300 pb-1 text-xs font-semibold focus:outline-none focus:border-[#2D5A43]">{product.lots.map((l) => <option key={l.id} value={l.id}>{formatNumber(l.units)} unidades · {formatCLP(l.price)}</option>)}</select></label>}
                    <p>Cada lote trae {formatNumber(lote.units)} unidades{lote.total_content != null && ` (${formatContenido(lote.total_content, product.content_unit)} en total)`} y cuesta {formatCLP(lote.price)} (≈ {formatCLP(lote.reference_unit_price)} por unidad sin envío).</p>
                    {(product.origin || product.shelf_life_days) && <p>{product.origin && `Origen: ${product.origin}`}{product.origin && product.shelf_life_days ? ' · ' : ''}{product.shelf_life_days && `Duración aprox.: ${product.shelf_life_days} días`}</p>}
                    {product.storage && <p>Almacenamiento: {product.storage}</p>}
                  </div>}
                  <div className="grid grid-cols-2 gap-2 text-xs pt-1"><label><span className="text-[10px] text-stone-400 block">Lotes a comprar *</span><input required type="number" inputMode="numeric" min="1" max={LOTES_MAX} step="1" value={item.lots} onKeyDown={(e) => { if (['.', ',', 'e', 'E', '+', '-'].includes(e.key)) e.preventDefault(); }} onChange={(e) => { if (/^\d{0,5}$/.test(e.target.value)) updateItem(index, { lots: e.target.value.replace(/^0+(?=\d)/, '') }); }} className="w-full mt-1 bg-transparent border-b border-stone-300 pb-1 text-sm font-semibold focus:outline-none focus:border-[#2D5A43]"/></label><div><span className="text-[10px] text-stone-400 block">Unidades del pedido</span><strong className="block mt-1 pb-1 text-sm text-stone-800">{unidadesTotales != null ? `${formatNumber(unidadesTotales)} ${etiquetaUnidad(product.unit)}` : '—'}</strong></div></div>
                </div>;
              })}
            </div>
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center gap-2 border-b border-stone-100 pb-3"><ShoppingBag className="w-5 h-5 text-[#2D5A43]"/><h3 className="font-serif font-bold text-lg text-stone-900">Cuánto costará</h3></div>
            {!lineasListas && <p className="text-sm text-stone-500">Elige un producto y una cantidad entera de lotes para ver el costo.</p>}
            {lineasListas && errorCotizacion && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">No se pudo calcular el costo: {errorCotizacion}</p>}
            {lineasListas && !errorCotizacion && !cotizacion && <p className="text-sm text-stone-500">Calculando el costo…</p>}
            {cotizacion && <>
              <div className="divide-y divide-stone-100">
                {cotizacion.items.map((line) => <div key={line.product_id} className="py-3 space-y-1.5 text-xs">
                  <div className="flex justify-between gap-3"><span className="font-semibold text-sm text-stone-900">{line.product_name}</span><strong className="text-sm text-stone-900">{formatCLP(line.total)}</strong></div>
                  <p className="text-stone-500">{line.lots} {line.lots === 1 ? 'lote' : 'lotes'} × {formatCLP(line.lot_price)} = {formatCLP(line.subtotal)} · envío estimado {formatCLP(line.shipping_amount)} · {formatNumber(line.total_units)} {etiquetaUnidad(line.unit)}{line.content_amount != null && ` (${formatContenido(line.content_amount * line.total_units, line.content_unit)} en total)`}</p>
                  <p className="text-[#2D5A43] font-semibold">Cada persona paga {formatCLP(line.unit_price)} por unidad{line.content_amount != null && ` de ${formatContenido(line.content_amount, line.content_unit)}`} que se lleve.</p>
                </div>)}
              </div>
              <dl className="space-y-1.5 text-sm border-t border-stone-100 pt-3">
                <div className="flex justify-between"><dt className="text-stone-500">Productos</dt><dd className="text-stone-800">{formatCLP(cotizacion.subtotal)}</dd></div>
                <div className="flex justify-between"><dt className="text-stone-500">Envío estimado ({cotizacion.shipping_rate_bps / 100}%)</dt><dd className="text-stone-800">{formatCLP(cotizacion.shipping_amount)}</dd></div>
                <div className="flex justify-between font-bold text-base"><dt className="text-stone-900">Total del pedido</dt><dd className="text-[#2D5A43]">{formatCLP(cotizacion.total)}</dd></div>
              </dl>
              <p className="text-[11px] text-stone-400 leading-relaxed">Precio por unidad = (precio del lote + envío) ÷ unidades del lote. El envío es una estimación de ejemplo y se reparte entre todas las unidades; cada integrante paga solo las unidades que se lleve.</p>
            </>}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4"><p className="text-xs text-stone-500">Los integrantes de tu comunidad podrán sumar unidades hasta completar la meta de cada producto.</p><button disabled={saving || !communityId || !cotizacion} className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs whitespace-nowrap cursor-pointer">{saving ? 'Guardando…' : 'Publicar pedido comunitario'}</button></div>
        </div>}

        {modo === 'comunidad' && <div className="lg:col-span-2 flex flex-col justify-end"><div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4"><p className="text-xs text-stone-500">Crea un espacio para coordinar compras colectivas con tus vecinos.</p><button disabled={saving} className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs">{saving ? 'Guardando…' : 'Crear comunidad'}</button></div></div>}
        {error && <p className="lg:col-span-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}
      </form>
    </div>
  );
}
