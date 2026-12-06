import { useState } from 'react';
import { ArrowLeft, Calendar, Clock, Lock, Package, Target } from 'lucide-react';
import { comunidadesDeUsuario } from '../api/comunidades';
import { crearPedido } from '../api/pedidos';
import { Aviso, CajaError, Cargando, clasesCampo } from '../componentes/ui';
import { useCarga } from '../hooks/useCarga';
import { useUsuario } from '../usuarios/UsuarioContext';
import {
  CATALOGO,
  CATEGORIAS,
  ahorroPorcentaje,
  productoPorId,
} from '../catalogo/catalogoDemo';
import { UNIDADES, cantidadConUnidad, esFechaFutura, formatoCLP } from '../utils/formato';

const HORA_POR_DEFECTO = '18:00';

// Combina fecha y hora locales en un ISO 8601 con zona horaria (lo exige la API).
const cierreComoIso = (fecha, hora) =>
  new Date(`${fecha}T${hora || HORA_POR_DEFECTO}`).toISOString();

// El backend no guarda productos: lo elegido del catálogo se deja escrito en la
// descripción del pedido (la meta y la unidad sí viajan como campos propios).
function descripcionDelPedido(producto, meta, notas) {
  const lineas = [
    `Producto: ${producto.nombre} (${producto.formato})`,
    `Proveedor: ${producto.proveedor}`,
    `Meta del proveedor: ${cantidadConUnidad(meta.cantidad, producto.unidad)} a ${formatoCLP(meta.precio)} por ${UNIDADES[producto.unidad].corta}`,
  ];

  return notas.trim() ? `${lineas.join('\n')}\n\n${notas.trim()}` : lineas.join('\n');
}

export default function Orden({ comunidad: comunidadFija, onVolver, onCreado }) {
  const usuario = useUsuario();
  const misComunidades = useCarga(() => comunidadesDeUsuario(usuario.id), [usuario.id]);

  const [eleccion, setEleccion] = useState('');
  const [categoria, setCategoria] = useState('Todos');
  const [productoId, setProductoId] = useState(CATALOGO[0].id);
  const [cantidadMeta, setCantidadMeta] = useState(null);
  const [tituloEditado, setTituloEditado] = useState(null);
  const [notas, setNotas] = useState('');
  const [fecha, setFecha] = useState('');
  const [hora, setHora] = useState(HORA_POR_DEFECTO);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);

  const lista = misComunidades.datos ?? [];
  const comunidadId = comunidadFija?.id ?? (eleccion || lista[0]?.id || '');
  const comunidad = comunidadFija ?? lista.find((c) => c.id === comunidadId);
  const esMiembro = lista.some((c) => c.id === comunidadId);

  // El producto fija la unidad; la meta es una de las que ofrece su proveedor.
  const producto = productoPorId(productoId);
  const meta = producto.metas.find((m) => m.cantidad === cantidadMeta) ?? producto.metas[0];
  const titulo = tituloEditado ?? producto.nombre;

  const cierreValido = fecha === '' || esFechaFutura(cierreComoIso(fecha, hora));
  const errorCierre = fecha !== '' && !cierreValido;

  const puedeEnviar =
    titulo.trim() !== '' &&
    cierreValido &&
    esMiembro &&
    !enviando &&
    misComunidades.datos !== null;

  const enviar = async (evento) => {
    evento.preventDefault();
    if (!puedeEnviar) return;

    setEnviando(true);
    setError(null);

    try {
      const pedido = await crearPedido({
        comunidadId,
        creadoPor: usuario.id,
        titulo: titulo.trim(),
        descripcion: descripcionDelPedido(producto, meta, notas),
        meta: meta.cantidad,
        unidad: producto.unidad,
        cierraEn: fecha ? cierreComoIso(fecha, hora) : null,
      });
      onCreado(pedido, comunidad);
    } catch (e) {
      setError(e);
      setEnviando(false);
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
            {comunidad ? comunidad.name : 'PEDIDO'} • PEDIDO COMUNITARIO
          </span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">
            Juntar compras al por mayor
          </h1>
        </div>
      </div>

      {misComunidades.error && (
        <CajaError error={misComunidades.error} onReintentar={misComunidades.recargar} />
      )}

      {misComunidades.datos === null && !misComunidades.error ? (
        <Cargando />
      ) : (
        <form onSubmit={enviar} className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Columna Izquierda: Detalles del Pedido */}
          <div className="space-y-5 lg:col-span-2">
            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
              <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">
                Información General
              </h3>

              {/* Comunidad */}
              <div className="space-y-1.5 text-xs">
                <label htmlFor="pedido-comunidad" className="font-semibold text-stone-700 block">
                  Comunidad *
                </label>
                {comunidadFija ? (
                  <p className="text-sm font-semibold text-stone-800">{comunidadFija.name}</p>
                ) : (
                  <select
                    id="pedido-comunidad"
                    value={comunidadId}
                    onChange={(e) => setEleccion(e.target.value)}
                    disabled={lista.length === 0}
                    className={clasesCampo}
                  >
                    {lista.length === 0 && <option value="">No perteneces a ninguna comunidad</option>}
                    {lista.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                )}
                {misComunidades.datos && !esMiembro && (
                  <Aviso tono="alerta" className="mt-2">
                    {comunidadFija
                      ? `${usuario.nombre} no es miembro de esta comunidad, así que no puede crear pedidos en ella. `
                      : `${usuario.nombre} no pertenece a ninguna comunidad. `}
                    Cambia de usuario desde la cabecera, crea una comunidad o pide a un administrador
                    que te incorpore.
                  </Aviso>
                )}
              </div>

              {/* Producto del catálogo */}
              <div className="space-y-2 text-xs">
                <span className="font-semibold text-stone-700 block">Producto del catálogo *</span>

                <div className="flex gap-2 overflow-x-auto pb-1">
                  {['Todos', ...CATEGORIAS].map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setCategoria(c)}
                      className={`text-xs px-3 py-1.5 rounded-lg font-medium whitespace-nowrap cursor-pointer transition-colors ${
                        categoria === c
                          ? 'bg-[#2D5A43] text-white'
                          : 'bg-stone-50 border border-stone-200 text-stone-600 hover:bg-stone-100'
                      }`}
                    >
                      {c}
                    </button>
                  ))}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3" role="radiogroup" aria-label="Producto">
                  {CATALOGO.filter((c) => categoria === 'Todos' || c.categoria === categoria).map(
                    (item) => {
                      const activo = item.id === productoId;

                      return (
                        <button
                          key={item.id}
                          type="button"
                          role="radio"
                          aria-checked={activo}
                          onClick={() => {
                            setProductoId(item.id);
                            setCantidadMeta(null);
                          }}
                          className={`text-left rounded-xl border p-3 space-y-1 transition-colors cursor-pointer ${
                            activo
                              ? 'bg-[#E1EFE6] border-[#2D5A43]/60'
                              : 'bg-stone-50 border-stone-200 hover:border-[#2D5A43]/40'
                          }`}
                        >
                          <span className="flex items-center gap-2 text-sm font-semibold text-stone-900">
                            <Package className="w-4 h-4 text-[#2D5A43] shrink-0" /> {item.nombre}
                          </span>
                          <span className="block text-[11px] text-stone-500">
                            {item.formato} · {item.proveedor}
                          </span>
                          <span className="block text-[11px] text-stone-500">
                            Se mide en {UNIDADES[item.unidad].nombre.toLowerCase()}
                          </span>
                        </button>
                      );
                    },
                  )}
                </div>
              </div>

              {/* Nombre del pedido */}
              <div className="space-y-1.5 text-xs">
                <label htmlFor="pedido-titulo" className="font-semibold text-stone-700 block">
                  Nombre del pedido comunitario *
                </label>
                <input
                  id="pedido-titulo"
                  type="text"
                  value={titulo}
                  onChange={(e) => setTituloEditado(e.target.value)}
                  maxLength={150}
                  className={clasesCampo}
                />
              </div>

              {/* Notas */}
              <div className="space-y-1.5 text-xs">
                <label htmlFor="pedido-notas" className="font-semibold text-stone-700 block">
                  Notas para tus vecinos
                </label>
                <textarea
                  id="pedido-notas"
                  rows="3"
                  value={notas}
                  onChange={(e) => setNotas(e.target.value)}
                  maxLength={1500}
                  placeholder="Ej.: Retiro en la sede vecinal el sábado a las 18:00."
                  className={`${clasesCampo} resize-none`}
                />
                <p className="text-[11px] text-stone-400">
                  El producto, el proveedor y la meta se agregan solos a la descripción del pedido.
                </p>
              </div>
            </div>

            {/* Plazo */}
            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
              <h3 className="font-serif font-bold text-base text-stone-900 border-b border-stone-100 pb-2">
                Plazo
              </h3>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="space-y-1.5">
                  <label htmlFor="pedido-fecha" className="font-semibold text-stone-700 flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5 text-stone-400" /> Fecha límite
                  </label>
                  <input
                    id="pedido-fecha"
                    type="date"
                    value={fecha}
                    onChange={(e) => setFecha(e.target.value)}
                    className={clasesCampo}
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="pedido-hora" className="font-semibold text-stone-700 flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5 text-stone-400" /> Hora
                  </label>
                  <input
                    id="pedido-hora"
                    type="time"
                    value={hora}
                    onChange={(e) => setHora(e.target.value)}
                    disabled={fecha === ''}
                    className={`${clasesCampo} disabled:opacity-50`}
                  />
                </div>
              </div>

              {errorCierre ? (
                <p className="text-[11px] text-red-600">La fecha límite debe estar en el futuro.</p>
              ) : (
                <p className="text-[11px] text-stone-400">
                  Opcional. Pasada la fecha, nadie más puede sumarse ni retirarse. Sin fecha, el
                  pedido queda abierto hasta que lo cierres.
                </p>
              )}
            </div>
          </div>

          {/* Columna Derecha: Meta y Acción */}
          <div className="space-y-5 lg:col-span-1">
            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
              <div className="flex items-center gap-2 border-b border-stone-100 pb-3">
                <Target className="w-5 h-5 text-[#2D5A43]" />
                <h3 className="font-serif font-bold text-lg text-stone-900">Meta del pedido</h3>
              </div>

              <p className="text-xs text-stone-500 flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5 shrink-0" />
                {producto.nombre} se mide en {UNIDADES[producto.unidad].nombre.toLowerCase()}.
              </p>

              <div className="space-y-2" role="radiogroup" aria-label="Meta del proveedor">
                {producto.metas.map((opcion) => {
                  const activa = opcion.cantidad === meta.cantidad;

                  return (
                    <button
                      key={opcion.cantidad}
                      type="button"
                      role="radio"
                      aria-checked={activa}
                      onClick={() => setCantidadMeta(opcion.cantidad)}
                      className={`w-full text-left rounded-xl border p-3 flex items-center justify-between gap-3 transition-colors cursor-pointer ${
                        activa
                          ? 'bg-[#E1EFE6] border-[#2D5A43]/60'
                          : 'bg-stone-50 border-stone-200 hover:border-[#2D5A43]/40'
                      }`}
                    >
                      <span>
                        <span className="block text-sm font-bold text-stone-900">
                          {cantidadConUnidad(opcion.cantidad, producto.unidad)}
                        </span>
                        <span className="block text-[11px] text-stone-500">
                          {formatoCLP(opcion.precio)} por {UNIDADES[producto.unidad].corta}
                        </span>
                      </span>
                      <span className="text-[11px] font-bold text-[#2D5A43] bg-white px-2 py-1 rounded-full">
                        Ahorras {ahorroPorcentaje(producto, opcion)} %
                      </span>
                    </button>
                  );
                })}
              </div>

              <p className="text-[11px] text-stone-400">
                Metas fijadas por {producto.proveedor}. Cada participante indica cuánto quiere y la
                suma nunca puede superar la meta. Precio normal de referencia:{' '}
                {formatoCLP(producto.precioNormal)} por {UNIDADES[producto.unidad].corta}.
              </p>
            </div>

            <div className="bg-white p-5 rounded-2xl border border-stone-200/80 shadow-sm space-y-4">
              <CajaError error={error} />

              <p className="text-xs text-stone-500">
                Al crear el pedido, los miembros de tu comunidad podrán empezar a sumar cantidades.
              </p>
              <button
                type="submit"
                disabled={!puedeEnviar}
                className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white font-semibold px-8 py-3.5 rounded-xl shadow-md transition-all text-xs whitespace-nowrap cursor-pointer"
              >
                {enviando ? 'Creando...' : 'Crear pedido comunitario'}
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
