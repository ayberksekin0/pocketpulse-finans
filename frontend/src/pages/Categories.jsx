import { useEffect, useState } from 'react';
import { Lock, Pencil, Trash2 } from 'lucide-react';
import api, { errorMessage } from '../api/client';
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, FormError, Input, Modal, PageHeader, Select, Spinner } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import useApi from '../hooks/useApi';
import useForm from '../hooks/useForm';

const COLORS = ['#0F5562', '#3F8590', '#6FA7B0', '#2E7D5B', '#7A9A3A', '#E5992B', '#C67E18', '#B5523B', '#9C4E7B', '#5F5AA2', '#95A19C'];

function CategoryForm({ open, onClose, category, onSaved }) {
  const toast = useToast();
  const form = useForm({ name: '', category_type: 'EXPENSE', color: COLORS[0] });
  useEffect(() => {
    if (open) form.reset(category ? { name: category.name, category_type: category.category_type, color: category.color } : { name: '', category_type: 'EXPENSE', color: COLORS[0] });
  }, [open, category]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = (e) => {
    e.preventDefault();
    form.submit((v) => (category ? api.patch(`/categories/${category.id}`, v) : api.post('/categories', v)), {
      onSuccess: () => {
        toast.success(category ? 'Kategori güncellendi.' : 'Kategori oluşturuldu.');
        onSaved();
        onClose();
      },
    });
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      size="sm"
      title={category ? 'Kategoriyi düzenle' : 'Yeni kategori'}
      footer={<><Button variant="secondary" onClick={onClose}>Vazgeç</Button><Button type="submit" form="cat-form" loading={form.submitting}>Kaydet</Button></>}
    >
      <FormError message={form.formError} />
      <form id="cat-form" onSubmit={save} className="space-y-4">
        <Field label="Kategori adı" error={form.errors.name}>
          <Input value={form.values.name} onChange={form.set('name')} error={form.errors.name} placeholder="Örn. Kahve" />
        </Field>
        <Field label="Tür" error={form.errors.category_type}>
          <Select value={form.values.category_type} onChange={form.set('category_type')}>
            <option value="EXPENSE">Gider</option>
            <option value="INCOME">Gelir</option>
          </Select>
        </Field>
        <Field label="Renk" error={form.errors.color}>
          <div className="flex flex-wrap gap-2">
            {COLORS.map((c) => (
              <button key={c} type="button" onClick={() => form.setValues((v) => ({ ...v, color: c }))}
                className={`h-7 w-7 rounded-full ring-offset-2 ${form.values.color === c ? 'ring-2 ring-slate-700' : ''}`}
                style={{ background: c }} aria-label={`Renk ${c}`} />
            ))}
          </div>
        </Field>
      </form>
    </Modal>
  );
}

export default function Categories() {
  const toast = useToast();
  const { isAdmin } = useAuth();
  const { data, loading, error, reload } = useApi('/categories');
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [busy, setBusy] = useState(false);

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/categories/${deleting.id}`);
      toast.success('Kategori silindi.');
      reload();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
      setDeleting(null);
    }
  };

  const Column = ({ type, title }) => {
    const items = (data || []).filter((c) => c.category_type === type);
    return (
      <Card title={title} bodyClass="p-0">
        {!items.length ? <EmptyState title="Kategori yok" /> : (
          <ul className="divide-y divide-slate-100">
            {items.map((c) => {
              const editable = !c.is_system || isAdmin;
              return (
                <li key={c.id} className="flex items-center justify-between gap-2 px-5 py-2.5">
                  <span className="flex items-center gap-2.5">
                    <span className="h-3 w-3 rounded-full" style={{ background: c.color }} />
                    <span className="text-sm font-medium text-slate-800">{c.name}</span>
                    {c.is_system ? <Badge>Sistem</Badge> : <Badge tone="green">Kişisel</Badge>}
                  </span>
                  {editable ? (
                    <span className="flex gap-1">
                      <button className="rounded p-1.5 text-slate-500 hover:bg-slate-100" onClick={() => { setEditing(c); setFormOpen(true); }} aria-label="Düzenle"><Pencil className="h-4 w-4" /></button>
                      <button className="rounded p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-600" onClick={() => setDeleting(c)} aria-label="Sil"><Trash2 className="h-4 w-4" /></button>
                    </span>
                  ) : <Lock className="h-4 w-4 text-slate-300" title="Sistem kategorisi" />}
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    );
  };

  return (
    <>
      <PageHeader
        title="Kategoriler"
        description="Sistem kategorileri herkes için ortaktır ve yalnızca yöneticiler değiştirebilir. Kendi kategorilerinizi ekleyebilirsiniz."
        actions={<Button onClick={() => { setEditing(null); setFormOpen(true); }}>Yeni kategori</Button>}
      />
      {loading && !data ? <Spinner /> : error ? <ErrorBox message={error} onRetry={reload} /> : (
        <div className="grid gap-6 md:grid-cols-2">
          <Column type="EXPENSE" title="Gider kategorileri" />
          <Column type="INCOME" title="Gelir kategorileri" />
        </div>
      )}
      <CategoryForm open={formOpen} onClose={() => setFormOpen(false)} category={editing} onSaved={reload} />
      <ConfirmDialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={remove}
        loading={busy}
        message={`"${deleting?.name}" kategorisi silinecek. İşlem veya bütçede kullanılan kategoriler silinemez.`}
      />
    </>
  );
}
