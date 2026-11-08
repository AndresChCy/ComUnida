import React from 'react';
import { Search, MapPin, Plus, Users, ShoppingBag, ArrowRight } from 'lucide-react';

export default function Orden({ onVolver }) {
  return (
    <div className="space-y-8">
      {/* Banner Principal / Hero */}
      <div className="bg-white rounded-3xl p-6 md:p-10 border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-3 max-w-2xl text-center md:text-left">
          <h1 className="font-serif text-3xl sm:text-4xl lg:text-5xl font-bold leading-tight text-stone-900">
            Texto de ejemplo
          </h1>
        </div>

        <button
          onClick={onVolver}
          className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold px-6 py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-all whitespace-nowrap cursor-pointer"
        >
          <Plus className="w-4 h-4" /> Volver
        </button>
      </div>
    </div>
  );
}