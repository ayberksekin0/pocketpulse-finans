import { Component } from 'react';

/** Beklenmeyen bir arayüz hatasında beyaz ekran yerine anlaşılır bir mesaj gösterir. */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error('Arayüz hatası:', error, info);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="card max-w-md p-8 text-center">
          <h1 className="text-lg font-semibold text-slate-900">Beklenmeyen bir hata oluştu</h1>
          <p className="mt-2 text-sm text-slate-600">Sayfayı yenileyerek tekrar deneyebilirsiniz. Sorun devam ederse çıkış yapıp yeniden giriş yapın.</p>
          <button className="mt-5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700" onClick={() => window.location.assign('/')}>
            Ana sayfaya dön
          </button>
        </div>
      </div>
    );
  }
}
