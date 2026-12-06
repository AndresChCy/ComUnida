import { useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import { crearComunidad } from '../api/comunidades';
import { Aviso, CajaError, clasesCampo } from '../componentes/ui';
import { useUsuario } from '../usuarios/UsuarioContext';

export default function NuevaComunidad({ onVolver, onCreada }) {
  const usuario = useUsuario();
  const [nombre, setNombre] = useState('');
  const [ubicacion, setUbicacion] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState(null);

  const puedeEnviar = nombre.trim() !== '' && ubicacion.trim() !== '' && !enviando;

  const enviar = async (evento) => {
    evento.preventDefault();
    if (!puedeEnviar) return;

    setEnviando(true);
    setError(null);

    try {
      const comunidad = await crearComunidad({
        nombre: nombre.trim(),
        ubicacion: ubicacion.trim(),
        descripcion: descripcion.trim(),
        creadaPor: usuario.id,
      });
      onCreada(comunidad);
    } catch (e) {
      setError(e);
      setEnviando(false);
    }
  };

  return (
    <div className="space-y-6 max-w-2xl mx-auto">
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
            NUEVA COMUNIDAD
          </span>
          <h1 className="font-serif text-2xl md:text-3xl font-bold text-stone-900 leading-tight">
            Crea tu comunidad
          </h1>
        </div>
      </div>

      <form
        onSubmit={enviar}
        className="bg-white p-5 md:p-6 rounded-2xl border border-stone-200/80 shadow-sm space-y-5"
      >
        <div className="space-y-1.5 text-xs">
          <label htmlFor="nombre-comunidad" className="font-semibold text-stone-700 block">
            Nombre de la comunidad *
          </label>
          <input
            id="nombre-comunidad"
            type="text"
            value={nombre}
            onChange={(e) => setNombre(e.target.value)}
            maxLength={100}
            placeholder="Ej.: Vecinos de Lorenzo Arenas"
            className={clasesCampo}
          />
        </div>

        <div className="space-y-1.5 text-xs">
          <label htmlFor="ubicacion-comunidad" className="font-semibold text-stone-700 block">
            Ubicación *
          </label>
          <input
            id="ubicacion-comunidad"
            type="text"
            value={ubicacion}
            onChange={(e) => setUbicacion(e.target.value)}
            maxLength={150}
            placeholder="Ej.: Concepción"
            className={clasesCampo}
          />
        </div>

        <div className="space-y-1.5 text-xs">
          <label htmlFor="descripcion-comunidad" className="font-semibold text-stone-700 block">
            Descripción
          </label>
          <textarea
            id="descripcion-comunidad"
            rows="4"
            value={descripcion}
            onChange={(e) => setDescripcion(e.target.value)}
            maxLength={2000}
            placeholder="¿Quiénes son y qué suelen comprar juntos?"
            className={`${clasesCampo} resize-none`}
          />
        </div>

        <Aviso>
          Quedarás como <strong>administrador</strong> de la comunidad ({usuario.nombre}) y podrás
          incorporar a otros miembros.
        </Aviso>

        <CajaError error={error} />

        <button
          type="submit"
          disabled={!puedeEnviar}
          className="w-full bg-[#2D5A43] hover:bg-[#234734] disabled:bg-stone-300 disabled:cursor-not-allowed text-white font-semibold py-3.5 rounded-xl shadow-md transition-all text-sm cursor-pointer"
        >
          {enviando ? 'Creando...' : 'Crear comunidad'}
        </button>
      </form>
    </div>
  );
}
