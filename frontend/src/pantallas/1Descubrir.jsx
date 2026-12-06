import { useState } from 'react';
import { Search, MapPin, Plus, ShoppingBag, CheckCircle2 } from 'lucide-react';
import { comunidadesDeUsuario, listarComunidades } from '../api/comunidades';
import { describirError } from '../api/client';
import { Aviso, CajaError, Cargando, PortadaComunidad } from '../componentes/ui';
import { useCarga } from '../hooks/useCarga';
import { useUsuario } from '../usuarios/UsuarioContext';

const TODAS = 'Todas';

export default function Descubrir({ onIrAOrden, onVerComunidad, onCrearComunidad }) {
  const usuario = useUsuario();
  const [busqueda, setBusqueda] = useState('');
  const [filtroActivo, setFiltroActivo] = useState(TODAS);

  const comunidades = useCarga(listarComunidades);
  // Para marcar a cuáles pertenece el usuario actual.
  const mias = useCarga(() => comunidadesDeUsuario(usuario.id), [usuario.id]);

  const idsMios = new Set((mias.datos ?? []).map((comunidad) => comunidad.id));
  const lista = comunidades.datos ?? [];

  // Filtros por ubicación, a partir de lo que realmente existe.
  const filtros = [TODAS, ...new Set(lista.map((comunidad) => comunidad.location))];

  const texto = busqueda.trim().toLowerCase();
  const comunidadesFiltradas = lista.filter((comunidad) => {
    const coincideTexto =
      comunidad.name.toLowerCase().includes(texto) ||
      (comunidad.description ?? '').toLowerCase().includes(texto) ||
      comunidad.location.toLowerCase().includes(texto);

    return coincideTexto && (filtroActivo === TODAS || comunidad.location === filtroActivo);
  });

  return (
    <div className="space-y-8">
      {/* Banner Principal / Hero */}
      <div className="bg-white rounded-3xl p-6 md:p-10 border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-3 max-w-2xl text-center md:text-left">
          <span className="text-xs tracking-wider uppercase font-bold text-[#2D5A43] bg-[#E1EFE6] px-3 py-1 rounded-full inline-block">
            COMPRA AL POR MAYOR
          </span>
          <h1 className="font-serif text-3xl sm:text-4xl lg:text-5xl font-bold leading-tight text-stone-900">
            Compra al por mayor con tu comunidad.
          </h1>
          <p className="text-sm sm:text-base text-stone-600">
            Junta pedidos con tu comunidad para comprar al por mayor y reducir el precio por unidad.
          </p>
        </div>

        <button
          type="button"
          onClick={onIrAOrden}
          className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold px-6 py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-all whitespace-nowrap cursor-pointer"
        >
          <Plus className="w-4 h-4" /> Crear un pedido comunitario
        </button>
      </div>

      {/* Buscador y Filtros */}
      <div className="bg-white rounded-2xl p-4 md:p-6 border border-stone-200/80 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <label htmlFor="buscar-comunidad" className="text-sm text-stone-700 font-semibold">
            Encuentra tu comunidad
          </label>
          <div className="flex items-center gap-1 text-xs text-stone-500">
            <MapPin className="w-4 h-4 text-[#2D5A43]" />
            <span>Filtra por ubicación o busca por nombre</span>
          </div>
        </div>

        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <input
              id="buscar-comunidad"
              type="text"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              placeholder="Buscar comunidad..."
              className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-4 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white transition-all"
            />
            <Search className="w-4 h-4 text-stone-400 absolute right-3.5 top-3.5" />
          </div>

          <div className="flex gap-2 overflow-x-auto pb-1 md:pb-0">
            {filtros.map((filtro) => (
              <button
                key={filtro}
                type="button"
                onClick={() => setFiltroActivo(filtro)}
                className={`text-xs px-4 py-2.5 rounded-xl font-medium whitespace-nowrap transition-colors cursor-pointer ${
                  filtroActivo === filtro
                    ? 'bg-[#2D5A43] text-white'
                    : 'bg-stone-50 hover:bg-stone-100 border border-stone-200 text-stone-600'
                }`}
              >
                {filtro}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Grid de Comunidades */}
      <div className="space-y-4">
        <h2 className="font-serif font-bold text-xl text-stone-900">Comunidades disponibles</h2>

        {mias.error && (
          <Aviso tono="alerta">
            No se pudo comprobar a qué comunidades perteneces: {describirError(mias.error).titulo}
          </Aviso>
        )}

        {comunidades.error ? (
          <CajaError error={comunidades.error} onReintentar={comunidades.recargar} />
        ) : comunidades.datos === null ? (
          <Cargando texto="Cargando comunidades..." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {comunidadesFiltradas.map((comunidad) => (
              <div
                key={comunidad.id}
                className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between"
              >
                <div>
                  <div className="relative">
                    <PortadaComunidad comunidad={comunidad} className="h-44 w-full" />
                    {idsMios.has(comunidad.id) && (
                      <span className="absolute top-3 right-3 text-[11px] font-bold bg-white text-[#2D5A43] px-2.5 py-1 rounded-full flex items-center gap-1 shadow-sm">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Eres miembro
                      </span>
                    )}
                  </div>

                  <div className="p-5 space-y-2">
                    <span className="text-xs tracking-wider uppercase font-bold text-[#C0603A] flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5" /> {comunidad.location}
                    </span>
                    <h3 className="font-serif font-bold text-xl text-stone-900">{comunidad.name}</h3>
                    {comunidad.description && (
                      <p className="text-xs text-stone-600 leading-relaxed pt-1 line-clamp-3">
                        {comunidad.description}
                      </p>
                    )}
                  </div>
                </div>

                <div className="p-5 pt-0">
                  <button
                    type="button"
                    onClick={() => onVerComunidad(comunidad)}
                    className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-xs font-semibold py-3 rounded-xl flex items-center justify-center gap-2 transition-colors cursor-pointer"
                  >
                    <ShoppingBag className="w-4 h-4" />
                    Ver comunidad y pedidos
                  </button>
                </div>
              </div>
            ))}

            {/* Opción para crear comunidad */}
            <div className="bg-[#E1EFE6]/50 rounded-2xl border-2 border-dashed border-[#2D5A43]/30 p-6 flex flex-col items-center justify-center text-center space-y-3 min-h-[250px]">
              <div className="w-12 h-12 rounded-full bg-white text-[#2D5A43] flex items-center justify-center shadow-sm">
                <Plus className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-serif font-bold text-lg text-stone-900">¿No encuentras tu comunidad?</h3>
                <p className="text-xs text-stone-600 max-w-xs mx-auto mt-1">
                  Crea un nuevo grupo para coordinar compras con tus vecinos de edificio o barrio.
                </p>
              </div>
              <button
                type="button"
                onClick={onCrearComunidad}
                className="text-xs bg-white border border-stone-200 hover:border-[#2D5A43] text-[#2D5A43] font-bold px-4 py-2.5 rounded-xl shadow-sm transition-all cursor-pointer"
              >
                + Crear nueva comunidad
              </button>
            </div>

            {comunidadesFiltradas.length === 0 && lista.length > 0 && (
              <p className="md:col-span-2 text-sm text-stone-500 self-center">
                Ninguna comunidad coincide con tu búsqueda.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
