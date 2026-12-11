import { Link } from 'react-router-dom';
import { Button } from '../components/ui';

export default function NotFound() {
  return (
    <div className="flex flex-col items-center py-20 text-center">
      <p className="text-5xl font-bold text-slate-300">404</p>
      <h1 className="mt-3 text-xl font-semibold text-slate-800">Sayfa bulunamadı</h1>
      <p className="mt-1 text-sm text-slate-500">Aradığınız sayfa taşınmış veya hiç var olmamış olabilir.</p>
      <Link to="/" className="mt-6"><Button>Genel bakışa dön</Button></Link>
    </div>
  );
}
