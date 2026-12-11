import { useEffect, useMemo, useState } from 'react';
import { Search, MapPin, Plus, ShoppingBag } from 'lucide-react';
import { apiGet } from '../api';

<<<<<<< HEAD
const FILTROS = ['Cerca de ti', 'Alimentación', 'Hogar'];
const IMAGEN_COMUNIDAD = 'https://upload.wikimedia.org/wikipedia/commons/3/3e/Edificio_Pedro_de_Valdivia%2C_Concepci%C3%B3n.jpg?utm_source=es.wikipedia.org&utm_campaign=index&utm_content=original';
=======
const COMUNIDADES_INICIALES = [
  {
    id: 'chiguayante',
    nombre: 'Comunidad Chiguayante',
    categoria: 'Alimentación',
    descripcion:
      'Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.',
    imagen: 'https://www.carriagada.cl/condominio-nuevo-chiguayante/img_1906/',
  },
  {
    id: 'penco',
    nombre: 'Comunidad Penco',
    categoria: 'Hogar',
    descripcion:
      'Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.',
    imagen: 'https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTcnY8HdiDP5k-e_-mYXgGNw1NkbM46qeZqHebjMoRmTw9kK-t1RMi4gJE&s=10',
  },
];
>>>>>>> Matias

export default function Descubrir({ onVerComunidad, onCrearComunidad }) {
  const [items, setItems] = useState([]);
  const [busqueda, setBusqueda] = useState('');
  const [filtroActivo, setFiltroActivo] = useState('Cerca de ti');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    apiGet('/communities/').then(setItems).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, []);

  const comunidadesFiltradas = useMemo(() => items.filter((c) => {
    const nombre = c.name || '';
    const descripcion = c.description || '';
    const ubicacion = c.location || '';
    const coincideTexto = `${nombre} ${descripcion} ${ubicacion}`.toLowerCase().includes(busqueda.toLowerCase());
    const categoria = c.category || c.categoria;
    const coincideCategoria = filtroActivo === 'Cerca de ti' || !categoria || categoria === filtroActivo;
    return coincideTexto && coincideCategoria;
  }), [items, busqueda, filtroActivo]);

  return (
    <div className="space-y-8">
      <div className="bg-white rounded-3xl p-6 md:p-10 border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-3 max-w-2xl text-center md:text-left">
          <span className="text-xs tracking-wider uppercase font-bold text-[#2D5A43] bg-[#E1EFE6] px-3 py-1 rounded-full inline-block">COMPRA AL POR MAYOR</span>
          <h1 className="font-serif text-3xl sm:text-4xl lg:text-5xl font-bold leading-tight text-stone-900">Compra al por mayor con tu comunidad.</h1>
          <p className="text-sm sm:text-base text-stone-600">Junta pedidos con tu comunidad para comprar al por mayor y reducir el precio por unidad.</p>
        </div>
        <button type="button" onClick={onCrearComunidad} className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold px-6 py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-all whitespace-nowrap cursor-pointer">
          <Plus className="w-4 h-4" /> Crear una comunidad
        </button>
      </div>

      <div className="bg-white rounded-2xl p-4 md:p-6 border border-stone-200/80 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <label className="text-sm text-stone-700 font-semibold">Encuentra tu comunidad</label>
          <div className="flex items-center gap-1 text-xs text-stone-500"><MapPin className="w-4 h-4 text-[#2D5A43]"/><span>Mostrando comunidades cerca de <strong>Concepción</strong></span></div>
        </div>
        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <input type="text" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} placeholder="Buscar comunidad o producto..." className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-4 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white transition-all"/>
            <Search className="w-4 h-4 text-stone-400 absolute right-3.5 top-3.5"/>
          </div>
          <div className="flex gap-2 overflow-x-auto pb-1 md:pb-0">
            {FILTROS.map((filtro) => <button key={filtro} type="button" onClick={() => setFiltroActivo(filtro)} className={`text-xs px-4 py-2.5 rounded-xl font-medium whitespace-nowrap transition-colors cursor-pointer ${filtroActivo === filtro ? 'bg-[#2D5A43] text-white' : 'bg-stone-50 hover:bg-stone-100 border border-stone-200 text-stone-600'}`}>{filtro}</button>)}
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <h2 className="font-serif font-bold text-xl text-stone-900">Comunidades disponibles</h2>
        {loading && <p className="text-sm text-stone-500">Cargando comunidades…</p>}
        {error && <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">No se pudieron cargar las comunidades: {error}</p>}
        {!loading && !error && comunidadesFiltradas.length === 0 && <p className="text-sm text-stone-500">No hay comunidades que coincidan con tu búsqueda.</p>}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {comunidadesFiltradas.map((comunidad) => (
            <div key={comunidad.id} className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between">
              <div>
                <div className="relative h-44 bg-stone-200"><img src={comunidad.image_url || comunidad.imagen || IMAGEN_COMUNIDAD} alt={comunidad.name} className="w-full h-full object-cover" onError={(e) => { e.currentTarget.src = IMAGEN_COMUNIDAD; }}/></div>
                <div className="p-5 space-y-2"><h3 className="font-serif font-bold text-xl text-stone-900">{comunidad.name}</h3><p className="text-xs text-stone-600 leading-relaxed pt-1">{comunidad.description || 'Juntamos pedidos comunitarios para comprar al por mayor y reducir el precio por unidad.'}</p><p className="text-xs text-stone-500 flex items-center gap-1 pt-1"><MapPin className="w-3.5 h-3.5"/>{comunidad.location || 'Ubicación no especificada'}</p></div>
              </div>
              <div className="p-5 pt-0"><button type="button" onClick={() => onVerComunidad(comunidad)} className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-xs font-semibold py-3 rounded-xl flex items-center justify-center gap-2 transition-colors cursor-pointer"><ShoppingBag className="w-4 h-4"/>Ver comunidad / pedidos</button></div>
            </div>
          ))}
          <div className="bg-[#E1EFE6]/50 rounded-2xl border-2 border-dashed border-[#2D5A43]/30 p-6 flex flex-col items-center justify-center text-center space-y-3 min-h-[250px]">
            <div className="w-12 h-12 rounded-full bg-white text-[#2D5A43] flex items-center justify-center shadow-sm"><Plus className="w-6 h-6"/></div>
            <div><h3 className="font-serif font-bold text-lg text-stone-900">¿No encuentras tu comunidad?</h3><p className="text-xs text-stone-600 max-w-xs mx-auto mt-1">Crea un nuevo grupo para coordinar compras con tus vecinos de edificio o barrio.</p></div>
            <button type="button" onClick={onCrearComunidad} className="text-xs bg-white border border-stone-200 hover:border-[#2D5A43] text-[#2D5A43] font-bold px-4 py-2.5 rounded-xl shadow-sm transition-all cursor-pointer">+ Crear nueva comunidad</button>
          </div>
        </div>
      </div>
    </div>
  );
}
