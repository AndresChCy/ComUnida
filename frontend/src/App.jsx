import { useEffect, useState } from 'react';
import { apiGet } from './api';
import Descubrir from './pantallas/1Descubrir';
import Comunidad from './pantallas/3Comunidad';
import Orden from './pantallas/4Orden';
import Compra from './pantallas/5Compra';

export default function App() {
  const [pantalla, setPantalla] = useState('descubrir');
  const [comunidad, setComunidad] = useState(null);
  const [pedido, setPedido] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [aviso, setAviso] = useState(null);

  // Al volver de Webpay la dirección trae ?pago=<resultado>&pedido=<id>: se abre ese pedido.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const estado = params.get('pago');
    if (!estado) return undefined;
    const pedidoId = params.get('pedido');
    window.history.replaceState({}, '', window.location.pathname);
    let activo = true;
    const abrir = async () => {
      const order = await (pedidoId ? apiGet(`/orders/${pedidoId}`) : Promise.resolve(null));
      const community = order ? await apiGet(`/communities/${order.community_id}`) : null;
      if (!activo || !order) return;
      setComunidad(community);
      setPedido(order);
      setAviso({ estado });
      setPantalla('compra');
    };
    abrir().catch(() => {});
    return () => { activo = false; };
  }, []);

  const volverComunidad = () => {
    setRefresh((v) => v + 1);
    setPantalla('comunidad');
  };

  return (
    <div className="min-h-screen bg-[#F7F5F0] text-stone-800 flex flex-col font-sans">
      <header className="bg-white border-b border-stone-200 sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <button type="button" onClick={() => { setComunidad(null); setPantalla('descubrir'); }} className="flex items-center gap-2 cursor-pointer">
            <span className="w-9 h-9 rounded-xl bg-[#2D5A43] text-white font-serif font-bold text-lg flex items-center justify-center shadow-sm">C</span>
            <span><strong className="font-serif text-xl text-[#2D5A43] tracking-tight block leading-none">ComUnida</strong><small className="text-[10px] text-stone-400 font-medium tracking-wider uppercase">El poder de ahorrar</small></span>
          </button>
          <div className="w-9 h-9 rounded-full bg-[#E1EFE6] text-[#2D5A43] font-bold text-xs flex items-center justify-center border border-[#2D5A43]/20" title="Usuario de prueba">LM</div>
        </div>
      </header>
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 sm:py-8">
        {pantalla === 'descubrir' && <Descubrir
          onVerComunidad={(item) => { setComunidad(item); setPantalla('comunidad'); }}
          onCrearComunidad={() => { setComunidad(null); setPantalla('orden'); }}
        />}
        {pantalla === 'comunidad' && comunidad && <Comunidad
          key={`${comunidad.id}-${refresh}`} comunidad={comunidad}
          onVolver={() => setPantalla('descubrir')}
          onCrearPedido={() => setPantalla('orden')}
          onVerPedido={(item) => { setPedido(item); setPantalla('compra'); }}
        />}
        {pantalla === 'orden' && <Orden comunidad={comunidad}
          onVolver={() => setPantalla(comunidad ? 'comunidad' : 'descubrir')}
          onCreado={(item) => { setPedido(item); setPantalla('compra'); }} />}
        {pantalla === 'compra' && pedido && <Compra
          key={pedido.id} pedido={pedido} comunidad={comunidad}
          aviso={aviso} onCerrarAviso={() => setAviso(null)}
          onVolver={volverComunidad} />}
      </main>
    </div>
  );
}
