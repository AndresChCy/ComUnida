import { useMemo, useState } from 'react';
import { ArrowLeft, Package, ShoppingBag } from 'lucide-react';
import { apiPost } from '../api';
import { useCatalogo } from '../catalogo';
import { SHIPPING_RATE_BPS, formatCLP, formatContenidoOferta, formatNumber, precioUnidadEstimado } from '../precios';

const MAX_DIAS_CIERRE = 7; // el backend rechaza fechas límite a más de una semana

// Valor para <input type="datetime-local"> (hora local, sin zona): «YYYY-MM-DDTHH:mm».
const aInputLocal = (fecha) => {
  const local = new Date(fecha.getTime() - fecha.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 16);
};

export default function Orden({ comunidad, onVolver, onCreado }) {
  const [description, setDescription] = useState('');
  const [title, setTitle] = useState('');
  const [closing, setClosing] = useState('');
  const [productoElegido, setProductoElegido] = useState(null);
  const [loteElegido, setLoteElegido] = useState(null); // id de la oferta (lote) elegida como meta
  const [error, setError] = useState('');
  // Límites de la fecha de cierre, calculados al abrir el formulario (el máximo nunca supera «ahora + 7 días» del servidor).
  const limites = useMemo(() => {
    const ahora = Date.now();
    return { min: aInputLocal(new Date(ahora + 60_000)), max: aInputLocal(new Date(ahora + MAX_DIAS_CIERRE * 86_400_000 - 60_000)) };
  }, []);
  const [saving, setSaving] = useState(false);

  // GET /catalog: productos comprables con su proveedor y sus lotes (solo se ofrecen los cobrables en CLP).
  const { productos, cargando: cargandoCatalogo, error: errorCatalogo } = useCatalogo();
  const categorias = [...new Set(productos.map((p) => p.category))];
  const producto = productos.find((p) => p.id === productoElegido) ?? productos[0] ?? null;
  // Metas prefijadas = lotes que publica el proveedor. Si no se eligió ninguna, la de menor precio por unidad.
  const lotes = producto?.lotes ?? [];
  const oferta = lotes.find((o) => o.id === loteElegido) ?? producto?.oferta ?? null;

  const tituloAutomatico = producto?.name ?? null;
  // La meta del pedido se expresa en UNIDADES y es exactamente la cantidad del lote elegido.
  const metaUnidades = oferta ? oferta.quantity : null;

  // Estimación del costo (el backend calcula el precio oficial al crear el pedido).
  const subtotal = oferta ? oferta.total_price : null;
  const envio = subtotal != null ? Math.round((subtotal * SHIPPING_RATE_BPS) / 10000) : null;

  async function submit(e) {
    e.preventDefault();
    setError('');

    if (!producto || !oferta) {
      setError('Selecciona un producto y una de sus metas.');
      return;
    }
    // `closing_at` es obligatoria, debe ser futura, a lo más en 7 días y llevar zona horaria (toISOString la incluye).
    const cierre = closing ? new Date(closing).getTime() : NaN;
    if (Number.isNaN(cierre)) {
      setError('Elige la fecha y hora límite del pedido.');
      return;
    }
    if (cierre <= Date.now()) {
      setError('La fecha límite debe ser posterior a este momento.');
      return;
    }
    if (cierre > Date.now() + MAX_DIAS_CIERRE * 86_400_000) {
      setError(`La fecha límite no puede ser más de ${MAX_DIAS_CIERRE} días después de hoy.`);
      return;
    }

    setSaving(true);
    try {
      // La persona que crea el pedido sale del token: no se envía `created_by`.
      const order = await apiPost('/orders', {
        community_id: comunidad.id,
        title: (tituloAutomatico ?? (title.trim() || 'Pedido comunitario')).slice(0, 150),
        description: description.trim() || null,
        items: [{ product_id: producto.id, goal_amount: String(metaUnidades), unit: 'UNIT', lot_offer_id: oferta.id }],
        closing_at: new Date(closing).toISOString(),
      });
      onCreado(order);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  const contenido = formatContenidoOferta(oferta);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button type="button" onClick={onVolver} className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer" title="Volver"><ArrowLeft className="w-5 h-5" /></button>
        <div>
          <span className="text-xs tracking-wider uppercase font-bold text-[#535BE0]">{comunidad?.name || 'COMUNIDAD'} • PEDIDO COMUNITARIO</span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">Juntar compras al por mayor</h1>
        </div>
      </div>

      <form onSubmit={submit} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-5 lg:col-span-1">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">Información general</h3>
            <label className="block space-y-1.5 text-xs">
              <span className="font-semibold text-stone-700">Nombre del pedido comunitario *</span>
              <input value={tituloAutomatico ?? title} readOnly={tituloAutomatico != null} maxLength={150} onChange={(e) => setTitle(e.target.value)} placeholder="Ej. Despensa compartida" className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white read-only:text-stone-500" />
              <span className="block text-[11px] text-stone-400">El pedido se llama como el producto elegido.</span>
            </label>
            <label className="block space-y-1.5 text-xs">
              <span className="font-semibold text-stone-700">Descripción</span>
              <textarea value={description} maxLength={2000} onChange={(e) => setDescription(e.target.value)} rows="4" placeholder="Detalles del pedido o proveedor..." className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white resize-none" />
            </label>
            <label className="block space-y-1.5 text-xs">
              <span className="font-semibold text-stone-700">Fecha y hora límite *</span>
              <input required type="datetime-local" min={limites.min} max={limites.max} value={closing} onChange={(e) => setClosing(e.target.value)} className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm" />
              <span className="block text-[11px] text-stone-400">Pasada esta fecha nadie más puede sumarse ni pagar. Es obligatoria y puede ser hasta {MAX_DIAS_CIERRE} días desde hoy.</span>
            </label>
          </div>
        </div>

        <div className="space-y-5 lg:col-span-2 flex flex-col">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex justify-between items-center border-b border-stone-100 pb-3">
              <div className="flex items-center gap-2"><Package className="w-5 h-5 text-[#535BE0]" /><h3 className="font-serif font-bold text-lg text-stone-900">Producto del pedido</h3></div>
            </div>
            {cargandoCatalogo && <p className="text-sm text-stone-500">Cargando catálogo…</p>}
            {errorCatalogo && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">No se pudo cargar el catálogo: {errorCatalogo}</p>}
            {!cargandoCatalogo && !errorCatalogo && productos.length === 0 && <p className="text-sm text-stone-500">El catálogo no tiene productos disponibles.</p>}
            <p className="text-xs text-stone-500">Cada pedido es de un solo producto, para llegar más fácil a la meta. Elige la meta del pedido entre las que ofrece el proveedor: cada meta equivale a un lote completo y sus unidades se reparten entre quienes participen.</p>

            {producto && oferta && (
              <div className="bg-stone-50 p-4 rounded-xl border border-stone-200/80 space-y-3">
                {producto.imagen && <img src={producto.imagen} alt={producto.name} className="w-full h-40 object-contain rounded-xl bg-white" />}
                <div>
                  <span className="text-[10px] text-stone-400 font-semibold uppercase block">Producto</span>
                  <select value={producto.id} onChange={(e) => { setProductoElegido(e.target.value); setLoteElegido(null); }} className="w-full mt-1 font-bold text-stone-800 text-sm bg-transparent border-b border-stone-300 pb-2 focus:outline-none focus:border-[#535BE0]">
                    {categorias.map((categoria) => (
                      <optgroup key={categoria} label={categoria}>
                        {productos.filter((p) => p.category === categoria).map((p) => (
                          <option key={p.id} value={p.id}>{p.name}{p.brand ? ` · ${p.brand}` : ''}</option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </div>

                <div className="text-[11px] text-stone-500 space-y-1">
                  {producto.description && <p>{producto.description}</p>}
                  <p>
                    {producto.brand ? `${producto.brand} · ` : ''}{oferta.unit_of_measure || 'Unidad'}
                    {contenido && <> · <strong className="text-stone-700">{contenido} por unidad</strong></>}
                  </p>
                  <p>Proveedor: {producto.supplier?.name}</p>
                </div>

                <fieldset className="space-y-2 pt-1">
                  <legend className="text-[10px] text-stone-400 font-semibold uppercase mb-1">Meta del pedido *</legend>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {lotes.map((lote) => {
                      const elegido = lote.id === oferta.id;
                      const contenidoLote = formatContenidoOferta(lote);
                      return (
                        <label key={lote.id} className={`block cursor-pointer rounded-xl border p-3 text-xs transition-colors ${elegido ? 'border-[#535BE0] bg-[#E1E2FA]/60 ring-1 ring-[#535BE0]' : 'border-stone-200 bg-white hover:border-stone-300'}`}>
                          <input type="radio" name="meta-pedido" value={lote.id} checked={elegido} onChange={() => setLoteElegido(lote.id)} className="sr-only" />
                          <strong className="block text-sm text-stone-900">{formatNumber(lote.quantity)} uds.</strong>
                          <span className="block text-stone-600 mt-0.5">{formatCLP(lote.total_price)} el lote{contenidoLote ? ` · ${contenidoLote} c/u` : ''}</span>
                          <span className="block text-[11px] text-stone-400">≈ {formatCLP(lote.total_price / lote.quantity)} por unidad sin envío</span>
                        </label>
                      );
                    })}
                  </div>
                  <p className="text-[11px] text-stone-400">La meta se completa cuando la comunidad reúne las {formatNumber(metaUnidades)} unidades de este lote.</p>
                </fieldset>
              </div>
            )}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center gap-2 border-b border-stone-100 pb-3"><ShoppingBag className="w-5 h-5 text-[#535BE0]" /><h3 className="font-serif font-bold text-lg text-stone-900">Cuánto costará (estimado)</h3></div>
            {subtotal == null ? (
              <p className="text-sm text-stone-500">Elige un producto y una meta para ver el costo.</p>
            ) : (
              <>
                <div className="py-1 space-y-1.5 text-xs">
                  <div className="flex justify-between gap-3"><span className="font-semibold text-sm text-stone-900">{producto.name}</span><strong className="text-sm text-stone-900">{formatCLP(subtotal + envio)}</strong></div>
                  <p className="text-stone-500">Lote de {formatNumber(metaUnidades)} uds. a {formatCLP(subtotal)} · envío estimado {formatCLP(envio)}</p>
                  <p className="text-[#535BE0] font-semibold">Cada persona pagaría aprox. {formatCLP(precioUnidadEstimado(oferta))} por unidad{contenido ? ` de ${contenido}` : ''} que se lleve.</p>
                </div>
                <dl className="space-y-1.5 text-sm border-t border-stone-100 pt-3">
                  <div className="flex justify-between"><dt className="text-stone-500">Productos</dt><dd className="text-stone-800">{formatCLP(subtotal)}</dd></div>
                  <div className="flex justify-between"><dt className="text-stone-500">Envío estimado ({SHIPPING_RATE_BPS / 100}%)</dt><dd className="text-stone-800">{formatCLP(envio)}</dd></div>
                  <div className="flex justify-between font-bold text-base"><dt className="text-stone-900">Total del pedido</dt><dd className="text-[#535BE0]">{formatCLP(subtotal + envio)}</dd></div>
                </dl>
                <p className="text-[11px] text-stone-400 leading-relaxed">Estimación: precio por unidad = (precio del lote + envío) ÷ unidades del lote, redondeado hacia arriba. El precio definitivo lo calcula el sistema al publicar el pedido y se muestra en la compra; cada integrante paga solo las unidades que se lleve.</p>
              </>
            )}
          </div>

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
            <p className="text-xs text-stone-500">Los integrantes de tu comunidad podrán sumar unidades hasta completar la meta de cada producto.</p>
            <button disabled={saving || !comunidad?.id || !oferta || !closing} className="w-full md:w-auto bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white font-semibold px-8 py-3.5 rounded-full shadow-md transition-all text-xs whitespace-nowrap cursor-pointer">
              {saving ? 'Guardando…' : 'Publicar pedido comunitario'}
            </button>
          </div>
        </div>

        {error && <p className="lg:col-span-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}
      </form>
    </div>
  );
}
