import { useState } from 'react';
import {
  ArrowLeft,
  Users,
  Minus,
  Plus,
  MapPin,
  Calendar,
  CheckCircle2,
  Package,
  ShoppingBag,
} from 'lucide-react';

// Datos de ejemplo mientras no exista backend.
// Las unidades comprometidas de cada producto suman las unidades actuales de la compra.
const PRODUCTOS_POR_COMPRA = {
  despensa: [
    {
      id: 'arroz',
      nombre: 'Arroz redondo',
      formato: 'Paquete de 1 kg',
      cantidadPorUnidad: 1,
      medida: 'kg',
      precio: 1680,
      comprometidas: 42,
    },
    {
      id: 'lenteja',
      nombre: 'Lenteja pardina',
      formato: 'Paquete de 1 kg',
      cantidadPorUnidad: 1,
      medida: 'kg',
      precio: 2240,
      comprometidas: 30,
    },
  ],
  limpieza: [
    {
      id: 'detergente',
      nombre: 'Detergente líquido',
      formato: 'Bidón de 3 L',
      cantidadPorUnidad: 3,
      medida: 'L',
      precio: 3200,
      comprometidas: 24,
    },
    {
      id: 'lavalozas',
      nombre: 'Lavalozas concentrado',
      formato: 'Pack 4 × 750 ml',
      cantidadPorUnidad: 3,
      medida: 'L',
      precio: 3900,
      comprometidas: 14,
    },
  ],
};

const COMPRA_EJEMPLO = {
  id: 'despensa',
  nombre: 'Despensa compartida',
  productos: 'Arroz y lentejas',
  participantes: 18,
  unidadesActuales: 72,
  unidadesObjetivo: 100,
  fechaLimite: '25 nov.',
  horaCierre: '18:00',
  fechaRecogida: '28 nov. · 18:00',
  imagen: 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=1200&q=80',
};

const COMUNIDAD_EJEMPLO = {
  nombre: 'Comunidad Chiguayante',
  puntoEntrega: 'Sede vecinal, Av. Manuel Rodríguez 1234',
};

const formatoCLP = (valor) => `${valor.toLocaleString('es-CL')} CLP`;
const plural = (n, singular, pluralTexto) => (n === 1 ? singular : pluralTexto);
const textoUnidades = (n) => `${n} ${plural(n, 'unidad', 'unidades')}`;

// Agrupa las cantidades por medida, p. ej. "8 kg" o "6 L · 2 kg".
function resumenMedidas(items) {
  const porMedida = {};
  items.forEach(({ producto, cantidad }) => {
    porMedida[producto.medida] =
      (porMedida[producto.medida] ?? 0) + cantidad * producto.cantidadPorUnidad;
  });
  return Object.entries(porMedida)
    .map(([medida, valor]) => `${valor.toLocaleString('es-CL')} ${medida}`)
    .join(' · ');
}

function ImagenConRespaldo({ src, alt, className }) {
  const [fallo, setFallo] = useState(!src);

  if (fallo) {
    return (
      <div className={`${className} bg-[#E1EFE6] flex items-center justify-center`}>
        <Package className="w-10 h-10 text-[#2D5A43]/50" />
      </div>
    );
  }

  return <img src={src} alt={alt} onError={() => setFallo(true)} className={`${className} object-cover`} />;
}

function BarraProgreso({ porcentaje }) {
  return (
    <div className="w-full h-2 bg-stone-200 rounded-full overflow-hidden">
      <div
        className="h-full bg-[#2D5A43] rounded-full transition-all"
        style={{ width: `${Math.min(porcentaje, 100)}%` }}
      />
    </div>
  );
}

function SelectorCantidad({ cantidad, nombre, onCambiar }) {
  return (
    <div className="flex items-center gap-1 bg-white border border-stone-200 rounded-xl">
      <button
        type="button"
        onClick={() => onCambiar(Math.max(cantidad - 1, 0))}
        disabled={cantidad <= 0}
        className="p-3 text-stone-600 hover:text-[#2D5A43] disabled:text-stone-300 disabled:cursor-not-allowed cursor-pointer"
        title={`Quitar una unidad de ${nombre}`}
      >
        <Minus className="w-4 h-4" />
      </button>
      <span className="w-8 text-center font-bold text-stone-900">{cantidad}</span>
      <button
        type="button"
        onClick={() => onCambiar(cantidad + 1)}
        className="p-3 text-stone-600 hover:text-[#2D5A43] cursor-pointer"
        title={`Agregar una unidad de ${nombre}`}
      >
        <Plus className="w-4 h-4" />
      </button>
    </div>
  );
}

function TarjetaProducto({ producto, cantidad, onCambiar }) {
  const activo = cantidad > 0;

  return (
    <div
      className={`rounded-2xl border p-4 space-y-3 transition-colors ${
        activo ? 'bg-[#E1EFE6] border-[#2D5A43]/60' : 'bg-white border-stone-200/80'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="font-semibold text-sm text-stone-900">{producto.nombre}</p>
        <p className="text-sm font-bold text-[#2D5A43] whitespace-nowrap">
          {formatoCLP(producto.precio)} / ud.
        </p>
      </div>
      <p className="text-xs text-stone-500">
        {producto.formato} · {producto.comprometidas} uds. comprometidas
      </p>
      <div className="flex items-center justify-between gap-2">
        <SelectorCantidad cantidad={cantidad} nombre={producto.nombre} onCambiar={onCambiar} />
        <span className={`font-bold ${activo ? 'text-[#2D5A43]' : 'text-stone-300'}`}>
          {formatoCLP(cantidad * producto.precio)}
        </span>
      </div>
    </div>
  );
}

function DetalleItems({ items }) {
  return items.map(({ producto, cantidad }) => (
    <div key={producto.id} className="flex items-center justify-between text-xs text-stone-500">
      <span>
        {cantidad} × {producto.nombre}
      </span>
      <span className="text-stone-800">{formatoCLP(cantidad * producto.precio)}</span>
    </div>
  ));
}

export default function Compra({ compra: compraRecibida, comunidad: comunidadRecibida, onVolver }) {
  const compra = { ...COMPRA_EJEMPLO, ...compraRecibida };
  const comunidad = { ...COMUNIDAD_EJEMPLO, ...comunidadRecibida };
  const productos = PRODUCTOS_POR_COMPRA[compra.id] ?? PRODUCTOS_POR_COMPRA.despensa;

  // Cantidad elegida por producto, p. ej. { arroz: 6, lenteja: 2 }.
  const [cantidades, setCantidades] = useState({});
  const [pedidoConfirmado, setPedidoConfirmado] = useState(null);

  const cambiarCantidad = (id, valor) => setCantidades((prev) => ({ ...prev, [id]: valor }));

  const items = productos
    .map((producto) => ({ producto, cantidad: cantidades[producto.id] ?? 0 }))
    .filter((item) => item.cantidad > 0);
  const totalUnidades = items.reduce((suma, item) => suma + item.cantidad, 0);
  const total = items.reduce((suma, item) => suma + item.cantidad * item.producto.precio, 0);

  // Unidades ya sumadas por la comunidad (incluye mi pedido si ya lo confirmé).
  const unidadesBase = compra.unidadesActuales + (pedidoConfirmado?.totalUnidades ?? 0);
  const participantes = compra.participantes + (pedidoConfirmado ? 1 : 0);
  const porcentaje = Math.round((unidadesBase / compra.unidadesObjetivo) * 100);
  const faltan = Math.max(compra.unidadesObjetivo - unidadesBase, 0);
  const minimoAlcanzado = faltan === 0;

  // Simulación de cómo quedaría la compra con el pedido que estoy armando.
  const unidadesConMiPedido = unidadesBase + (pedidoConfirmado ? 0 : totalUnidades);
  const faltanConMiPedido = Math.max(compra.unidadesObjetivo - unidadesConMiPedido, 0);

  const sumarPedido = () => {
    if (totalUnidades === 0) return;
    setPedidoConfirmado({ items, totalUnidades, total });
  };

  const etiquetaEstado = minimoAlcanzado ? 'Mínimo alcanzado' : 'Mínimo pendiente';

  return (
    <div className="space-y-6">
      {/* Encabezado */}
      <div className="flex items-center gap-4 bg-white p-4 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-stone-100 hover:bg-stone-200 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div className="flex-1">
          <span className="text-xs tracking-wider uppercase font-bold text-[#C0603A]">
            {comunidad.nombre} • Compra colectiva
          </span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">
            {compra.nombre}
          </h1>
        </div>
        <div className="hidden sm:flex flex-col items-end gap-1.5">
          <span className="text-xs bg-[#E1EFE6] text-[#2D5A43] font-bold px-3 py-1 rounded-full">
            {etiquetaEstado}
          </span>
          <span className="text-xs text-stone-500 flex items-center gap-1">
            <Calendar className="w-3.5 h-3.5" /> Cierra {compra.fechaLimite} · {compra.horaCierre}
          </span>
        </div>
      </div>

      {/* Estado y cierre en celular */}
      <div className="flex sm:hidden items-center justify-between">
        <span className="text-xs bg-[#E1EFE6] text-[#2D5A43] font-bold px-3 py-1 rounded-full">
          {etiquetaEstado}
        </span>
        <span className="text-xs text-stone-500">
          Cierra {compra.fechaLimite} · {compra.horaCierre}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Columna izquierda: imagen y progreso de la compra */}
        <div className="space-y-5 lg:col-span-2">
          <ImagenConRespaldo
            src={compra.imagen}
            alt={compra.nombre}
            className="w-full h-48 sm:h-56 rounded-3xl shadow-sm"
          />

          <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <p className="text-sm font-semibold text-stone-800">
                {participantes} vecinos suman sus pedidos
              </p>
              <Users className="w-5 h-5 text-stone-400" />
            </div>

            <div className="flex items-end justify-between">
              <p className="text-stone-500 text-sm">
                <span className="font-serif font-bold text-4xl text-stone-900">{unidadesBase}</span>{' '}
                / {compra.unidadesObjetivo} uds.
              </p>
              <span className="text-sm font-bold text-[#2D5A43]">{porcentaje} %</span>
            </div>
            <BarraProgreso porcentaje={porcentaje} />

            <p className="text-sm font-bold text-stone-800">
              {minimoAlcanzado
                ? '¡Mínimo al por mayor alcanzado! El pedido se confirmará al cierre.'
                : `Mínimo al por mayor no alcanzado. Faltan ${faltan} unidades.`}
            </p>
            <p className="text-xs text-stone-500 leading-relaxed">
              La comunidad suma pedidos de {compra.productos.toLowerCase()} para alcanzar{' '}
              {compra.unidadesObjetivo} unidades y acceder al precio al por mayor. Si no llegamos, no
              se confirma el pedido ni se cobra.
            </p>
          </div>

          <div className="bg-white p-4 rounded-2xl border border-stone-200/80 shadow-sm flex items-start gap-3">
            <MapPin className="w-5 h-5 text-[#2D5A43] shrink-0 mt-0.5" />
            <p className="text-xs text-stone-600 leading-relaxed">
              <span className="font-semibold text-stone-800">Retiro: {compra.fechaRecogida}</span>
              <br />
              {comunidad.puntoEntrega} · sujeto a confirmación del mínimo
            </p>
          </div>
        </div>

        {/* Columna derecha: cantidades por producto y confirmación */}
        <div className="space-y-5 lg:col-span-3">
          {pedidoConfirmado ? (
            <div className="bg-[#E1EFE6] rounded-2xl border border-[#2D5A43]/30 p-6 space-y-4">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="w-8 h-8 text-[#2D5A43] shrink-0" />
                <div>
                  <h2 className="font-serif font-bold text-xl text-stone-900">¡Pedido sumado!</h2>
                  <p className="text-xs text-stone-600">
                    Te avisaremos cuando la compra cierre el {compra.fechaLimite}.
                  </p>
                </div>
              </div>
              <div className="bg-white rounded-xl p-4 space-y-2">
                <DetalleItems items={pedidoConfirmado.items} />
                <div className="flex items-center justify-between border-t border-stone-100 pt-2 text-sm">
                  <span className="font-semibold text-stone-800">Total</span>
                  <span className="font-bold text-stone-900">{formatoCLP(pedidoConfirmado.total)}</span>
                </div>
              </div>
              <p className="text-xs text-stone-600">
                {minimoAlcanzado
                  ? 'Con tu pedido la comunidad alcanzó el mínimo. ¡Se activa el precio al por mayor!'
                  : `Aún faltan ${faltan} unidades para activar el precio al por mayor. ¡Invita a tus vecinos!`}
              </p>
              <button
                type="button"
                onClick={onVolver}
                className="w-full bg-white border border-stone-200 hover:border-[#2D5A43] text-[#2D5A43] text-sm font-semibold py-3 rounded-full transition-all cursor-pointer"
              >
                Volver a la comunidad
              </button>
            </div>
          ) : (
            <>
              {/* Cantidades por producto */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="font-serif font-bold text-xl text-stone-900">Elige tus productos</h2>
                  <span className="text-xs font-bold text-[#2D5A43]">
                    {productos.length} disponibles
                  </span>
                </div>
                <p className="text-xs text-stone-500">
                  Ajusta la cantidad de cada uno. Puedes combinar varios productos.
                </p>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {productos.map((producto) => (
                    <TarjetaProducto
                      key={producto.id}
                      producto={producto}
                      cantidad={cantidades[producto.id] ?? 0}
                      onCambiar={(valor) => cambiarCantidad(producto.id, valor)}
                    />
                  ))}
                </div>
              </div>

              {/* Resumen del importe */}
              <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-3">
                {items.length > 0 ? (
                  <>
                    <p className="text-xs font-bold text-[#2D5A43]">
                      {textoUnidades(totalUnidades)} · {items.length}{' '}
                      {plural(items.length, 'producto', 'productos')} · {resumenMedidas(items)}
                    </p>
                    <DetalleItems items={items} />
                  </>
                ) : (
                  <p className="text-xs text-stone-500">
                    Aún no has elegido productos. Usa los botones + para sumar unidades.
                  </p>
                )}
                <div className="flex items-end justify-between border-t border-stone-100 pt-3">
                  <span className="font-semibold text-stone-800">Tu total</span>
                  <span className="font-serif font-bold text-3xl text-[#2D5A43]">
                    {formatoCLP(total)}
                  </span>
                </div>
                <p className="text-xs text-stone-500">
                  Precio al por mayor sujeto al mínimo. Con tu pedido: {unidadesConMiPedido} /{' '}
                  {compra.unidadesObjetivo} unidades.
                </p>
              </div>

              <button
                type="button"
                onClick={sumarPedido}
                disabled={totalUnidades === 0}
                className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
              >
                <ShoppingBag className="w-4 h-4" />
                {totalUnidades === 0
                  ? 'Elige al menos un producto'
                  : `Sumar mi pedido · ${formatoCLP(total)}`}
              </button>

              {totalUnidades > 0 && (
                <p className="text-xs text-stone-500 leading-relaxed">
                  Tu compromiso se confirma si la comunidad alcanza el mínimo.{' '}
                  {faltanConMiPedido > 0
                    ? `Con tus ${textoUnidades(totalUnidades)} aún faltarían ${faltanConMiPedido} para activar el precio al por mayor.`
                    : `¡Con tus ${textoUnidades(totalUnidades)} la comunidad alcanzaría el mínimo!`}
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
