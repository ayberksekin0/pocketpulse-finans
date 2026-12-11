import { useState } from 'react';
import { errorMessage, fieldErrors } from '../api/client';

/**
 * Basit form yardımcısı: alan değerleri, gönderim durumu ve API hatalarını yönetir.
 *
 *   const form = useForm({ name: '' });
 *   form.submit(async (values) => api.post('/x', values), { onSuccess })
 */
export default function useForm(initial) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const set = (name) => (e) => {
    const value = e?.target ? (e.target.type === 'checkbox' ? e.target.checked : e.target.value) : e;
    setValues((v) => ({ ...v, [name]: value }));
    setErrors((er) => ({ ...er, [name]: undefined }));
  };

  const reset = (next = initial) => {
    setValues(next);
    setErrors({});
    setFormError('');
  };

  const submit = async (fn, { onSuccess, onError } = {}) => {
    setSubmitting(true);
    setFormError('');
    setErrors({});
    try {
      const result = await fn(values);
      onSuccess?.(result);
      return result;
    } catch (err) {
      const fe = fieldErrors(err);
      setErrors(fe);
      // Alan hatası yoksa veya genel bir kural hatasıysa formun üstünde göster
      if (!Object.keys(fe).length || fe.body) setFormError(errorMessage(err));
      else setFormError('Lütfen işaretli alanları düzeltin.');
      onError?.(err);
      return undefined;
    } finally {
      setSubmitting(false);
    }
  };

  return { values, setValues, set, errors, formError, setFormError, submitting, submit, reset };
}
