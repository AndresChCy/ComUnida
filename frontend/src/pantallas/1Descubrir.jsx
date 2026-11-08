import React from 'react';
import { Search, MapPin, Plus, Users, ShoppingBag, ArrowRight } from 'lucide-react';

export default function Descubrir({ onIrAOrden }) {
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
          onClick={onIrAOrden}
          className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold px-6 py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-all whitespace-nowrap cursor-pointer"
        >
          <Plus className="w-4 h-4" /> Crear un pedido comunitario
        </button>
      </div>

      {/* Buscador y Filtros */}
      <div className="bg-white rounded-2xl p-4 md:p-6 border border-stone-200/80 shadow-sm space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <label className="text-sm text-stone-700 font-semibold">
            Encuentra tu comunidad
          </label>
          <div className="flex items-center gap-1 text-xs text-stone-500">
            <MapPin className="w-4 h-4 text-[#2D5A43]" />
            <span>Mostrando comunidades cerca de <strong>Concepción</strong></span>
          </div>
        </div>

        <div className="flex flex-col md:flex-row gap-3">
          <div className="relative flex-1">
            <input
              type="text"
              placeholder="Buscar comunidad o producto..."
              className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-4 pr-10 text-sm focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white transition-all"
            />
            <Search className="w-4 h-4 text-stone-400 absolute right-3.5 top-3.5" />
          </div>

          <div className="flex gap-2 overflow-x-auto pb-1 md:pb-0">
            <button className="bg-[#2D5A43] text-white text-xs px-4 py-2.5 rounded-xl font-medium whitespace-nowrap">
              Cerca de ti
            </button>
            <button className="bg-stone-50 hover:bg-stone-100 border border-stone-200 text-stone-600 text-xs px-4 py-2.5 rounded-xl whitespace-nowrap transition-colors">
              Alimentación
            </button>
            <button className="bg-stone-50 hover:bg-stone-100 border border-stone-200 text-stone-600 text-xs px-4 py-2.5 rounded-xl whitespace-nowrap transition-colors">
              Hogar
            </button>
          </div>
        </div>
      </div>

      {/* Grid de Comunidades */}
      <div className="space-y-4">
        <h2 className="font-serif font-bold text-xl text-stone-900">Comunidades disponibles</h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {/* Comunidad 1*/}
          <div className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between">
            <div>
              <div className="relative h-44 bg-stone-200">
                <img
                  src="https://images.genius.com/c9f25f2335e20a85ef1a2e1d0025a9c1.1000x1000x1.png"
                  alt="Comunidad La Alameda"
                  className="w-full h-full object-cover"
                />
              </div>

              <div className="p-5 space-y-2">
                <h3 className="font-serif font-bold text-xl text-stone-900">Comunidad Chiguayante</h3>
                <p className="text-xs text-stone-600 leading-relaxed pt-1">
                  Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.
                </p>
              </div>
            </div>

            <div className="p-5 pt-0">
              <button
                className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-xs font-semibold py-3 rounded-xl flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <ShoppingBag className="w-4 h-4" />
                Unirme a la comunidad / Ver pedidos
              </button>
            </div>
          </div>

          {/* Comunidad 2: Patio de Olavide */}
          <div className="bg-white rounded-2xl overflow-hidden border border-stone-200/80 shadow-sm hover:shadow-md transition-shadow flex flex-col justify-between">
            <div>
              <div className="relative h-44 bg-stone-200">
                <img
                  src="https://images.genius.com/c9f25f2335e20a85ef1a2e1d0025a9c1.1000x1000x1.png"
                  alt="Comunidad La Alameda"
                  className="w-full h-full object-cover"
                />
              </div>

              <div className="p-5 space-y-2">
                <h3 className="font-serif font-bold text-xl text-stone-900">Comunidad Penco</h3>
                <p className="text-xs text-stone-600 leading-relaxed pt-1">
                  Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.
                </p>
              </div>
            </div>

            <div className="p-5 pt-0">
              <button
                className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-xs font-semibold py-3 rounded-xl flex items-center justify-center gap-2 transition-colors cursor-pointer"
              >
                <ShoppingBag className="w-4 h-4" />
                Unirme a la comunidad / Ver pedidos
              </button>
            </div>
          </div>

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
            <button className="text-xs bg-white border border-stone-200 hover:border-[#2D5A43] text-[#2D5A43] font-bold px-4 py-2.5 rounded-xl shadow-sm transition-all cursor-pointer">
              + Crear nueva comunidad
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}