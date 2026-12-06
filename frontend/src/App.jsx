import { useState } from 'react';
import SelectorUsuario from './componentes/SelectorUsuario';
import Descubrir from './pantallas/1Descubrir';
import NuevaComunidad from './pantallas/2NuevaComunidad';
import Comunidad from './pantallas/3Comunidad';
import Orden from './pantallas/4Orden';
import Compra from './pantallas/5Compra';
import { useUsuario } from './usuarios/UsuarioContext';

export default function App() {
  const usuario = useUsuario();
  const [pantallaActual, setPantallaActual] = useState('descubrir');
  const [comunidadSeleccionada, setComunidadSeleccionada] = useState(null);
  const [compraSeleccionada, setCompraSeleccionada] = useState(null);

  const irADescubrir = () => {
    setComunidadSeleccionada(null);
    setPantallaActual('descubrir');
  };

  const verComunidad = (comunidad) => {
    setComunidadSeleccionada(comunidad);
    setPantallaActual('comunidad');
  };

  return (
    <div className="min-h-screen bg-[#F7F5F0] text-stone-800 flex flex-col font-sans">
      {/* Header Web */}
      <header className="bg-white border-b border-stone-200 sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div onClick={irADescubrir} className="flex items-center gap-2 cursor-pointer">
            <div className="w-9 h-9 rounded-xl bg-[#2D5A43] text-white font-serif font-bold text-lg flex items-center justify-center shadow-sm">
              C
            </div>
            <div>
              <span className="font-serif text-xl font-bold text-[#2D5A43] tracking-tight block leading-none">
                ComUnida
              </span>
              <span className="text-[10px] text-stone-400 font-medium tracking-wider uppercase">
                El poder de ahorrar
              </span>
            </div>
          </div>

          {/* Mientras no exista el servicio Users: cambia de usuario para probar. */}
          <SelectorUsuario />
        </div>
      </header>

      {/* Contenido Principal. La `key` con el id de usuario reinicia la pantalla
          al cambiar de usuario, para que todo se vuelva a pedir a la API. */}
      <main
        key={usuario.id}
        className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8"
      >
        {pantallaActual === 'descubrir' && (
          <Descubrir
            onIrAOrden={() => {
              setComunidadSeleccionada(null);
              setPantallaActual('orden');
            }}
            onVerComunidad={verComunidad}
            onCrearComunidad={() => setPantallaActual('nuevaComunidad')}
          />
        )}
        {pantallaActual === 'nuevaComunidad' && (
          <NuevaComunidad onVolver={irADescubrir} onCreada={verComunidad} />
        )}
        {pantallaActual === 'comunidad' && (
          <Comunidad
            key={comunidadSeleccionada.id}
            comunidad={comunidadSeleccionada}
            onVolver={irADescubrir}
            onCrearCompra={() => setPantallaActual('orden')}
            onVerCompra={(compra) => {
              setCompraSeleccionada(compra);
              setPantallaActual('compra');
            }}
          />
        )}
        {pantallaActual === 'compra' && (
          <Compra
            key={compraSeleccionada.id}
            compra={compraSeleccionada}
            comunidad={comunidadSeleccionada}
            onVolver={() =>
              comunidadSeleccionada ? setPantallaActual('comunidad') : irADescubrir()
            }
          />
        )}
        {pantallaActual === 'orden' && (
          <Orden
            comunidad={comunidadSeleccionada}
            onVolver={() =>
              comunidadSeleccionada ? setPantallaActual('comunidad') : irADescubrir()
            }
            onCreado={(pedido, comunidad) => {
              setComunidadSeleccionada(comunidad ?? null);
              setCompraSeleccionada(pedido);
              setPantallaActual('compra');
            }}
          />
        )}
      </main>
    </div>
  );
}
