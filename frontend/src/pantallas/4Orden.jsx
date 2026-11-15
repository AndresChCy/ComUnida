import React, { useState } from 'react';
import { ArrowLeft, Trash2, Plus, Calendar, Clock, MapPin, Package } from 'lucide-react';

export default function Orden({ onVolver }) {
  const [products, setProducts] = useState([
    { id: 1, name: 'Arroz redondo', unit: 'Paquete de 1 kg', price: '1680' },
    { id: 2, name: 'Lenteja pardina', unit: 'Paquete de 1 kg', price: '2240' },
  ]);

  const addProduct = () => {
    setProducts([
      ...products,
      { id: Date.now(), name: 'Nuevo Producto', unit: 'Formato / Unidad', price: '0,00' },
    ]);
  };

  const removeProduct = (id) => {
    if (products.length > 1) {
      setProducts(products.filter((p) => p.id !== id));
    }
  };

  return (
    <div className="space-y-6">
      {/* Encabezado Superior */}
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div>
          <span className="text-xs tracking-wider uppercase font-bold text-[#2D5A43]">
            CHIGUAYANTE • PEDIDO COMUNITARIO
          </span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">
            Juntar compras al por mayor
          </h1>
        </div>
      </div>

      {/* Formulario Estructurado en Grid para Escritorio */}
      <form onSubmit={(e) => e.preventDefault()} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Columna Izquierda: Detalles del Pedido y Entrega */}
        <div className="space-y-5 lg:col-span-1">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">
              Información General
            </h3>

            {/* Nombre del pedido */}
            <div className="space-y-1.5 text-xs">
              <label className="font-semibold text-stone-700 block">
                Nombre del pedido comunitario *
              </label>
              <input
                type="text"
                defaultValue="Despensa compartida"
                className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white"
              />
            </div>

            {/* Descripción */}
            <div className="space-y-1.5 text-xs">
              <label className="font-semibold text-stone-700 block">
                Descripción *
              </label>
              <textarea
                rows="3"
                defaultValue="Pedido comunitario al por mayor. Proveedor: Acuenta."
                className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white resize-none"
              />
            </div>

            {/* Cantidad mínima total */}
            <div className="space-y-1.5 text-xs">
              <label className="font-semibold text-stone-700 block">
                Cantidad mínima total del pedido *
              </label>
              <input
                type="text"
                defaultValue="100 paquetes (entre ambos productos)"
                className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none focus:ring-2 focus:ring-[#2D5A43] focus:bg-white"
              />
              <p className="text-[11px] text-stone-400">
                Se suman los paquetes de todos los productos para alcanzar el mínimo.
              </p>
            </div>
          </div>

          {/* Fechas y Entrega */}
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">
              Plazos y Recogida
            </h3>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="space-y-1.5">
                <label className="font-semibold text-stone-700 block">Fecha límite *</label>
                <div className="relative">
                  <input
                    type="text"
                    defaultValue="25 oct. 2026"
                    className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none pr-9"
                  />
                  <Calendar className="w-4 h-4 text-stone-400 absolute right-3 top-3.5" />
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="font-semibold text-stone-700 block">Hora *</label>
                <div className="relative">
                  <input
                    type="text"
                    defaultValue="18:00"
                    className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none pr-9"
                  />
                  <Clock className="w-4 h-4 text-stone-400 absolute right-3 top-3.5" />
                </div>
              </div>
            </div>

            <div className="space-y-1.5 text-xs">
              <label className="font-semibold text-stone-700 block">Punto de recogida *</label>
              <div className="relative">
                <input
                  type="text"
                  defaultValue="28 oct. - 18:00 - Recogida en Local de Chiguayante"
                  className="w-full bg-stone-50 border border-stone-200 rounded-xl p-3 text-stone-800 focus:outline-none pr-10"
                />
                <MapPin className="w-4 h-4 text-stone-400 absolute right-3 top-3.5" />
              </div>
            </div>
          </div>
        </div>

        {/* Columna Derecha: Catálogo de Productos y Acción */}
        <div className="space-y-5 lg:col-span-2 flex flex-col justify-between">
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex justify-between items-center border-b border-stone-100 pb-3">
              <div className="flex items-center gap-2">
                <Package className="w-5 h-5 text-[#2D5A43]" />
                <h3 className="font-serif font-bold text-lg text-stone-900">
                  Productos del pedido
                </h3>
              </div>
              <span className="text-xs bg-[#E1EFE6] text-[#2D5A43] font-bold px-3 py-1 rounded-full">
                {products.length} productos configurados
              </span>
            </div>

            {/* Lista de Productos en Grid de 2 columnas */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {products.map((product) => (
                <div
                  key={product.id}
                  className="bg-stone-50 p-4 rounded-xl border border-stone-200/80 space-y-3 relative"
                >
                  <button
                    type="button"
                    onClick={() => removeProduct(product.id)}
                    className="absolute top-3 right-3 text-stone-400 hover:text-red-500 transition-colors p-1 cursor-pointer"
                    title="Eliminar producto"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>

                  <div className="pr-6">
                    <span className="text-[10px] text-stone-400 font-semibold uppercase block">
                      Nombre del producto *
                    </span>
                    <input
                      type="text"
                      defaultValue={product.name}
                      className="w-full font-bold text-stone-800 text-sm bg-transparent border-b border-stone-300 pb-1 focus:outline-none focus:border-[#2D5A43]"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                    <div>
                      <span className="text-[10px] text-stone-400 block">Formato / Unidad *</span>
                      <input
                        type="text"
                        defaultValue={product.unit}
                        className="w-full text-stone-600 text-xs bg-transparent border-b border-stone-300 pb-1 focus:outline-none"
                      />
                    </div>
                    <div>
                      <span className="text-[10px] text-stone-400 block">Precio por unidad *</span>
                      <div className="flex items-center text-xs font-semibold text-stone-800 border-b border-stone-300 pb-1">
                        <span>{product.price} CLP</span>
                        <span className="text-[10px] text-stone-400 font-normal ml-1">(al por mayor)</span>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <button
              type="button"
              onClick={addProduct}
              className="w-full border-2 border-dashed border-[#2D5A43]/40 hover:border-[#2D5A43] text-[#2D5A43] py-3 rounded-xl font-semibold flex items-center justify-center gap-2 hover:bg-[#E1EFE6]/30 transition-all text-xs cursor-pointer"
            >
              <Plus className="w-4 h-4" /> Añadir otro producto a la lista
            </button>
          </div>

          {/* Botón Guardar */}
          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
            <p className="text-xs text-stone-500">
              Al hacer clic en publicar, los vecinos de tu comunidad podrán empezar a sumar unidades a este pedido.
            </p>
            <button
              type="submit"
              onClick={onVolver}
              className="w-full md:w-auto bg-[#2D5A43] hover:bg-[#234734] text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs whitespace-nowrap cursor-pointer"
            >
              Crear pedido comunitario
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}