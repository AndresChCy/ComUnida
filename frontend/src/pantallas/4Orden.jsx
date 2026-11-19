import { useEffect, useState } from 'react';
import { ArrowLeft, Plus, Trash2, Package } from 'lucide-react';
import { apiGet, apiPost, DEMO_USER_ID } from '../api';
import { productosDemo } from '../catalogoDemo';

const unidades = [
  { value: 'UNIT', label: 'Unidades' }, { value: 'KG', label: 'Kilogramos' },
  { value: 'G', label: 'Gramos' }, { value: 'L', label: 'Litros' }, { value: 'ML', label: 'Mililitros' },
];

export default function Orden({ comunidad, onVolver, onCreado }) {
  const [comunidades, setComunidades] = useState([]);
  const [modo, setModo] = useState(comunidad ? 'pedido' : 'comunidad');
  const [communityId, setCommunityId] = useState(comunidad?.id || '');
  const [name, setName] = useState('');
  const [location, setLocation] = useState('Concepción');
  const [description, setDescription] = useState('');
  const [title, setTitle] = useState('');
  const [closing, setClosing] = useState('');
  const [items, setItems] = useState([{ product_id: productosDemo[0].id, goal_amount: '20', unit: productosDemo[0].unidad }]);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiGet('/communities/').then((list) => {
      setComunidades(list);
      if (!communityId && list.length) setCommunityId(list[0].id);
    }).catch((e) => setError(e.message));
  }, []);

  function updateItem(index, patch) {
    setItems((current) => current.map((item, i) => i === index ? { ...item, ...patch } : item));
  }
  function addItem() {
    const available = productosDemo.find((p) => !items.some((item) => item.product_id === p.id));
    if (available) setItems((current) => [...current, { product_id: available.id, goal_amount: '20', unit: available.unidad }]);
  }

  async function submit(e) {
    e.preventDefault(); setError(''); setSaving(true);
    try {
      if (modo === 'comunidad') {
        await apiPost('/communities/', { name, location, description: description || null, created_by: DEMO_USER_ID });
        onVolver();
        return;
      }
      if (items.some((item) => !item.product_id || Number(item.goal_amount) <= 0)) {
        throw new Error('Selecciona un producto y una meta válida para cada línea.');
      }
      const body = {
        community_id: communityId, created_by: DEMO_USER_ID,
        title: title.trim() || `Pedido de ${items.length} producto(s)`,
        description: description || null,
        // Campos agregados de compatibilidad con el contrato anterior.
        goal_amount: items[0].goal_amount, unit: items[0].unit,
        items: items.map(({ product_id, goal_amount, unit }) => ({ product_id, goal_amount, unit })),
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
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Nombre del pedido comunitario *</span><input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Ej. Despensa compartida" className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white"/></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Descripción</span><textarea value={description} onChange={(e) => setDescription(e.target.value)} rows="4" placeholder="Detalles del pedido o proveedor..." className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white resize-none"/></label>
              <label className="block space-y-1.5 text-xs"><span className="font-semibold text-stone-700">Fecha y hora límite (opcional)</span><input type="datetime-local" value={closing} onChange={(e) => setClosing(e.target.value)} className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-sm"/></label>
            </>}
          </div>
        </div>

        {modo === 'pedido' && <div className="space-y-5 lg:col-span-2 flex flex-col">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex justify-between items-center border-b border-stone-100 pb-3"><div className="flex items-center gap-2"><Package className="w-5 h-5 text-[#2D5A43]"/><h3 className="font-serif font-bold text-lg text-stone-900">Productos del pedido</h3></div><span className="text-xs bg-[#E1EFE6] text-[#2D5A43] font-bold px-3 py-1 rounded-full">{items.length} productos configurados</span></div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {items.map((item, index) => {
                const product = productosDemo.find((p) => p.id === item.product_id);
                return <div key={`${item.product_id}-${index}`} className="bg-stone-50 p-4 rounded-xl border border-stone-200/80 space-y-3 relative">
                  {items.length > 1 && <button type="button" onClick={() => setItems((current) => current.filter((_, i) => i !== index))} className="absolute top-3 right-3 text-stone-400 hover:text-red-500 transition-colors p-1 cursor-pointer" title="Eliminar producto"><Trash2 className="w-4 h-4"/></button>}
                  <div className="pr-6"><span className="text-[10px] text-stone-400 font-semibold uppercase block">Producto {index + 1}</span><select value={item.product_id} onChange={(e) => { const p = productosDemo.find((x) => x.id === e.target.value); updateItem(index, { product_id: p.id, unit: p.unidad }); }} className="w-full mt-1 font-bold text-stone-800 text-sm bg-transparent border-b border-stone-300 pb-2 focus:outline-none focus:border-[#2D5A43]">{productosDemo.filter((p) => p.id === item.product_id || !items.some((line) => line.product_id === p.id)).map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}</select></div>
                  <div className="grid grid-cols-2 gap-2 text-xs pt-1"><label><span className="text-[10px] text-stone-400 block">Meta colectiva *</span><input required type="number" min="0.001" step="0.001" value={item.goal_amount} onChange={(e) => updateItem(index, { goal_amount: e.target.value })} className="w-full mt-1 bg-transparent border-b border-stone-300 pb-1 text-sm font-semibold focus:outline-none focus:border-[#2D5A43]"/></label><label><span className="text-[10px] text-stone-400 block">Unidad *</span><select value={item.unit} onChange={(e) => updateItem(index, { unit: e.target.value })} className="w-full mt-1 bg-transparent border-b border-stone-300 pb-1 text-sm focus:outline-none">{unidades.map((u) => <option key={u.value} value={u.value}>{u.label}</option>)}</select></label></div>
                  <p className="text-[11px] text-stone-400">ID de referencia: <code>{item.product_id}</code> · Precio referencial: ${product?.precioReferencial.toLocaleString('es-CL')}</p>
                </div>;
              })}
            </div>
            <button type="button" onClick={addItem} disabled={items.length >= productosDemo.length} className="w-full border-2 border-dashed border-[#2D5A43]/40 hover:border-[#2D5A43] disabled:opacity-40 text-[#2D5A43] py-3 rounded-xl font-semibold flex items-center justify-center gap-2 hover:bg-[#E1EFE6]/30 transition-all text-xs cursor-pointer"><Plus className="w-4 h-4"/>Añadir otro producto a la lista</button>
          </div>
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4"><p className="text-xs text-stone-500">Los integrantes de tu comunidad podrán sumar unidades hasta completar la meta de cada producto.</p><button disabled={saving || (modo === 'pedido' && (!communityId || !items.length))} className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs whitespace-nowrap cursor-pointer">{saving ? 'Guardando…' : 'Publicar pedido comunitario'}</button></div>
        </div>}

        {modo === 'comunidad' && <div className="lg:col-span-2 flex flex-col justify-end"><div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4"><p className="text-xs text-stone-500">Crea un espacio para coordinar compras colectivas con tus vecinos.</p><button disabled={saving} className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs">{saving ? 'Guardando…' : 'Crear comunidad'}</button></div></div>}
        {error && <p className="lg:col-span-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{error}</p>}
      </form>
    </div>
  );
}
