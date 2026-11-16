import { useState } from 'react';
import {
  ArrowLeft,
  Plus,
  ChevronRight,
  Users,
  ShoppingBag,
  Package,
  MapPin,
  Calendar,
  CheckCircle2,
  Info,
} from 'lucide-react';

// Datos de ejemplo mientras no exista backend.
const COMUNIDAD_EJEMPLO = {
  id: 'chiguayante',
  nombre: 'Comunidad Chiguayante',
  ubicacion: 'Chiguayante, Concepción',
  categoria: 'Alimentación',
  descripcion:
    'Juntamos pedidos comunitarios para comprar abarrotes al por mayor y reducir el precio por unidad.',
  imagen: 'https://images.unsplash.com/photo-1488459716781-31db52582fe9?w=1200&q=80',
  creadaEl: 'Marzo 2026',
  puntoEntrega: 'Sede vecinal, Av. Manuel Rodríguez 1234',
  miembros: [
    { id: 1, nombre: 'Laura Muñoz', iniciales: 'LM', rol: 'Administradora' },
    { id: 2, nombre: 'Pedro Soto', iniciales: 'PS', rol: 'Miembro' },
    { id: 3, nombre: 'Camila Rojas', iniciales: 'CR', rol: 'Miembro' },
    { id: 4, nombre: 'Jorge Fuentes', iniciales: 'JF', rol: 'Miembro' },
  ],
  totalMiembros: 48,
  compras: [
    {
      id: 'despensa',
      nombre: 'Despensa compartida',
      productos: 'Arroz y lentejas',
      precioDesde: 1680,
      participantes: 18,
      unidadesActuales: 72,
      unidadesObjetivo: 100,
      fechaLimite: '25 nov.',
      imagen: 'https://images.unsplash.com/photo-1586201375761-83865001e31c?w=1200&q=80',
    },
    {
      id: 'limpieza',
      nombre: 'Limpieza para casa',
      productos: 'Detergente y lavalozas',
      precioDesde: 3200,
      participantes: 11,
      unidadesActuales: 38,
      unidadesObjetivo: 40,
      fechaLimite: '27 nov.',
      imagen: null,
    },
  ],
};

const formatoCLP = (valor) => `${valor.toLocaleString('es-CL')} CLP`;

const PESTANAS = [
  { id: 'compras', etiqueta: 'Compras al por mayor' },
  { id: 'miembros', etiqueta: 'Miembros' },
  { id: 'info', etiqueta: 'Info' },
];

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

function CompraDestacada({ compra, onVerCompra }) {
  const faltan = Math.max(compra.unidadesObjetivo - compra.unidadesActuales, 0);
  const porcentaje = Math.round((compra.unidadesActuales / compra.unidadesObjetivo) * 100);

  return (
    <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm overflow-hidden flex flex-col md:flex-row">
      <ImagenConRespaldo
        src={compra.imagen}
        alt={compra.nombre}
        className="w-full h-44 md:h-auto md:w-2/5"
      />

      <div className="p-5 md:p-6 space-y-4 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs bg-[#E1EFE6] text-[#2D5A43] font-bold px-3 py-1 rounded-full">
            {faltan > 0 ? `Faltan ${faltan} uds.` : 'Meta alcanzada'}
          </span>
          <span className="text-xs text-stone-500 flex items-center gap-1">
            <Calendar className="w-3.5 h-3.5" /> Hasta el {compra.fechaLimite}
          </span>
        </div>

        <div className="space-y-1">
          <h3 className="font-serif font-bold text-2xl text-stone-900">{compra.nombre}</h3>
          <p className="text-xs text-stone-500">
            {compra.productos} · Desde {formatoCLP(compra.precioDesde)}/ud. · {compra.participantes}{' '}
            participantes
          </p>
        </div>

        <div className="space-y-2">
          <div className="flex items-end justify-between">
            <p className="text-stone-500 text-sm">
              <span className="font-serif font-bold text-2xl text-stone-900">
                {compra.unidadesActuales}
              </span>{' '}
              / {compra.unidadesObjetivo} uds.
            </p>
            <span className="text-sm font-bold text-[#2D5A43]">{porcentaje} %</span>
          </div>
          <BarraProgreso porcentaje={porcentaje} />
        </div>

        <button
          type="button"
          onClick={() => onVerCompra?.(compra)}
          className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
        >
          <ShoppingBag className="w-4 h-4" /> Ver compra y participar
        </button>
      </div>
    </div>
  );
}

function CompraCompacta({ compra, onVerCompra }) {
  return (
    <button
      type="button"
      onClick={() => onVerCompra?.(compra)}
      className="w-full bg-white rounded-2xl border border-stone-200/80 shadow-sm p-4 flex items-center gap-4 text-left hover:border-[#2D5A43]/40 transition-colors cursor-pointer"
    >
      <div className="w-10 h-10 rounded-xl bg-[#E1EFE6] text-[#2D5A43] flex items-center justify-center shrink-0">
        <Package className="w-5 h-5" />
      </div>
      <div className="flex-1 min-w-0">
        <p className="font-semibold text-sm text-stone-900">{compra.nombre}</p>
        <p className="text-xs text-stone-500 truncate">
          {compra.unidadesActuales} / {compra.unidadesObjetivo} uds. · Desde{' '}
          {formatoCLP(compra.precioDesde)} · Hasta el {compra.fechaLimite}
        </p>
      </div>
      <ChevronRight className="w-5 h-5 text-stone-400 shrink-0" />
    </button>
  );
}

function PestanaCompras({ compras, onVerCompra, onCrearCompra }) {
  const [destacada, ...resto] = compras;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-serif font-bold text-xl text-stone-900">Compras al por mayor</h2>
        <span className="text-xs font-bold text-[#2D5A43]">{compras.length} activas</span>
      </div>

      {destacada ? (
        <>
          <CompraDestacada compra={destacada} onVerCompra={onVerCompra} />
          {resto.map((compra) => (
            <CompraCompacta key={compra.id} compra={compra} onVerCompra={onVerCompra} />
          ))}
        </>
      ) : (
        <p className="text-sm text-stone-500 bg-white rounded-2xl border border-stone-200/80 p-6 text-center">
          Esta comunidad aún no tiene compras activas. ¡Crea la primera!
        </p>
      )}

      <button
        type="button"
        onClick={onCrearCompra}
        className="w-full bg-[#2D5A43] hover:bg-[#234734] text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
      >
        <Plus className="w-4 h-4" /> Crear una compra colectiva
      </button>
    </div>
  );
}

function PestanaMiembros({ miembros, total }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-serif font-bold text-xl text-stone-900">Miembros</h2>
        <span className="text-xs font-bold text-[#2D5A43]">{total} en total</span>
      </div>

      <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm divide-y divide-stone-100">
        {miembros.map((miembro) => (
          <div key={miembro.id} className="flex items-center gap-3 p-4">
            <div className="w-9 h-9 rounded-full bg-[#E1EFE6] text-[#2D5A43] font-bold text-xs flex items-center justify-center border border-[#2D5A43]/20">
              {miembro.iniciales}
            </div>
            <p className="flex-1 text-sm font-semibold text-stone-800">{miembro.nombre}</p>
            <span className="text-xs text-stone-500">{miembro.rol}</span>
          </div>
        ))}
        {total > miembros.length && (
          <p className="p-4 text-xs text-stone-500 text-center">
            y {total - miembros.length} vecinos más
          </p>
        )}
      </div>
    </div>
  );
}

function PestanaInfo({ comunidad }) {
  const filas = [
    { icono: MapPin, etiqueta: 'Ubicación', valor: comunidad.ubicacion },
    { icono: Package, etiqueta: 'Punto de entrega', valor: comunidad.puntoEntrega },
    { icono: Info, etiqueta: 'Categoría', valor: comunidad.categoria },
    { icono: Calendar, etiqueta: 'Creada', valor: comunidad.creadaEl },
  ];

  return (
    <div className="space-y-4">
      <h2 className="font-serif font-bold text-xl text-stone-900">Información</h2>
      <div className="bg-white rounded-2xl border border-stone-200/80 shadow-sm p-5 space-y-4">
        <p className="text-sm text-stone-600 leading-relaxed">{comunidad.descripcion}</p>
        <dl className="space-y-3">
          {filas.map(({ icono: Icono, etiqueta, valor }) => (
            <div key={etiqueta} className="flex items-start gap-3 text-sm">
              <Icono className="w-4 h-4 text-[#2D5A43] mt-0.5 shrink-0" />
              <dt className="text-stone-500 w-32 shrink-0">{etiqueta}</dt>
              <dd className="text-stone-800 font-medium">{valor}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

export default function Comunidad({
  comunidad: comunidadRecibida,
  esMiembro: esMiembroInicial = true,
  onVolver,
  onVerCompra,
  onCrearCompra,
}) {
  // Completa con datos de ejemplo lo que aún no viene desde Descubrir (miembros, compras, etc.).
  const comunidad = comunidadRecibida
    ? { ...COMUNIDAD_EJEMPLO, ubicacion: 'Concepción', ...comunidadRecibida }
    : COMUNIDAD_EJEMPLO;
  const [pestanaActiva, setPestanaActiva] = useState('compras');
  const [esMiembro, setEsMiembro] = useState(esMiembroInicial);

  return (
    <div className="space-y-6">
      {/* Encabezado con botón volver */}
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={onVolver}
          className="p-2 rounded-xl bg-white border border-stone-200 hover:bg-stone-100 text-stone-700 transition-colors cursor-pointer"
          title="Volver"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <span className="text-xs tracking-wider uppercase font-bold text-stone-500">
          Volver a comunidades
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Columna izquierda: presentación de la comunidad */}
        <div className="space-y-5 lg:col-span-1">
          <ImagenConRespaldo
            src={comunidad.imagen}
            alt={comunidad.nombre}
            className="w-full h-48 sm:h-56 rounded-3xl shadow-sm"
          />

          <div className="space-y-2">
            <span className="text-xs tracking-wider uppercase font-bold text-[#C0603A] flex items-center gap-1">
              <MapPin className="w-3.5 h-3.5" /> {comunidad.ubicacion}
            </span>
            <h1 className="font-serif text-3xl sm:text-4xl font-bold leading-tight text-stone-900">
              {comunidad.nombre}
            </h1>
            <p className="text-sm text-stone-600 leading-relaxed">{comunidad.descripcion}</p>
          </div>

          {/* Estadísticas y estado de membresía */}
          <div className="bg-[#E1EFE6] rounded-2xl p-5 flex items-center justify-between gap-4">
            <div className="flex gap-8">
              <div>
                <p className="font-serif font-bold text-3xl text-[#2D5A43]">{comunidad.totalMiembros}</p>
                <p className="text-xs text-stone-600">miembros</p>
              </div>
              <div>
                <p className="font-serif font-bold text-3xl text-[#2D5A43]">{comunidad.compras.length}</p>
                <p className="text-xs text-stone-600">compras al por mayor</p>
              </div>
            </div>

            {esMiembro ? (
              <span className="text-xs font-bold text-[#2D5A43] flex items-center gap-1 whitespace-nowrap">
                <CheckCircle2 className="w-4 h-4" /> Ya eres miembro
              </span>
            ) : (
              <button
                type="button"
                onClick={() => setEsMiembro(true)}
                className="text-xs bg-[#2D5A43] hover:bg-[#234734] text-white font-semibold px-4 py-2.5 rounded-xl flex items-center gap-1 whitespace-nowrap transition-colors cursor-pointer"
              >
                <Users className="w-4 h-4" /> Unirme
              </button>
            )}
          </div>
        </div>

        {/* Columna derecha: pestañas y contenido */}
        <div className="space-y-5 lg:col-span-2">
          <div className="flex gap-6 border-b border-stone-200 overflow-x-auto">
            {PESTANAS.map((pestana) => (
              <button
                key={pestana.id}
                type="button"
                onClick={() => setPestanaActiva(pestana.id)}
                className={`pb-3 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors cursor-pointer ${
                  pestanaActiva === pestana.id
                    ? 'border-[#2D5A43] text-[#2D5A43] font-bold'
                    : 'border-transparent text-stone-500 hover:text-stone-700'
                }`}
              >
                {pestana.etiqueta}
              </button>
            ))}
          </div>

          {pestanaActiva === 'compras' && (
            <PestanaCompras
              compras={comunidad.compras}
              onVerCompra={onVerCompra}
              onCrearCompra={onCrearCompra}
            />
          )}
          {pestanaActiva === 'miembros' && (
            <PestanaMiembros miembros={comunidad.miembros} total={comunidad.totalMiembros} />
          )}
          {pestanaActiva === 'info' && <PestanaInfo comunidad={comunidad} />}
        </div>
      </div>
    </div>
  );
}
