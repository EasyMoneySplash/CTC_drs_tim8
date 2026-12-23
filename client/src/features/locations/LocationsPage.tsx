import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { getAccessToken } from '../../shared/auth-session';
import { validateImage } from '../users/user-validation';
import { requestJson } from '../../shared/api';
import { getMe } from '../users/users-api';
import type { PublicUser } from '../users/users-api';
import './locations.css';

const fields = {
  name: 'Naziv lokacije',
  water_type: 'Tip vode',
  latitude: 'Geografska širina',
  longitude: 'Geografska dužina',
  target_fish: 'Ciljne ribe',
  difficulty: 'Težina ribolova',
  season: 'Sezona',
  time_of_day: 'Doba dana',
  duration_minutes: 'Trajanje (min)',
  angler_count: 'Broj ribolovaca',
  equipment: 'Oprema',
  bait: 'Mamci',
  technique: 'Tehnika ribolova',
  tags: 'Oznake',
};
const levels: Record<string, string> = {
  beginner: 'Početnik',
  intermediate: 'Srednji',
  advanced: 'Napredni',
};
const keys = Object.keys(fields) as (keyof typeof fields)[];
const bounds: Record<string, number> = { latitude: 90, longitude: 180 };
const limits: Record<string, number> = { name: 160, water_type: 60, season: 100, time_of_day: 100 };
const api = '/api/locations';
type Spot = Record<keyof typeof fields, string | string[] | number> & {
  id: string;
  author_id: string;
  image_key?: string | null;
};
function listField(k: string) {
  return k === 'tags' || k === 'target_fish';
}
function numeric(k: string) {
  return Object.hasOwn(bounds, k) || k === 'duration_minutes' || k === 'angler_count';
}
function decode(value: unknown): Spot | undefined {
  if (!value || typeof value !== 'object') return;
  const row = value as Spot;
  if (typeof row.id !== 'string' || typeof row.author_id !== 'string') return;
  for (const k of keys) {
    const v = row[k];
    if (
      listField(k)
        ? !Array.isArray(v) || !v.every((item) => typeof item === 'string')
        : typeof v !== (numeric(k) ? 'number' : 'string')
    )
      return;
  }
  return row;
}
function collection(value: unknown) {
  if (
    !value ||
    typeof value !== 'object' ||
    !('locations' in value) ||
    !Array.isArray(value.locations)
  )
    return;
  const rows = value.locations.map(decode);
  if (rows.every((row) => row !== undefined)) return rows;
  return undefined;
}
function display(row: Spot, k: keyof typeof fields) {
  const v = row[k];
  if (Array.isArray(v)) return v.join(', ');
  return k === 'difficulty' ? levels[v] : String(v);
}
function Photo({ id }: { id: string }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    const control = new AbortController();
    let objectUrl = '';
    async function load() {
      const token = getAccessToken();
      if (!token) return;
      const response = await fetch(api + '/' + encodeURIComponent(id) + '/image', {
        headers: { Authorization: 'Bearer ' + token },
        signal: control.signal,
        redirect: 'error',
      });
      if (!response.ok) throw new Error('image');
      const blob = await response.blob();
      if (!control.signal.aborted) {
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      }
    }
    void load().catch(() => {
      if (!control.signal.aborted) setUrl('error');
    });
    return () => {
      control.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);
  if (url === 'error') return <p>Slika nije dostupna.</p>;
  return url ? (
    <img
      src={url}
      alt="Slika lokacije"
      style={{ width: '100%', maxHeight: 360, objectFit: 'contain' }}
    />
  ) : null;
}
function message(status: number) {
  if (status === 413 || status === 415) return 'Izaberi PNG, JPEG ili WEBP do 1 MB.';
  if (status === 403) return 'Nemaš dozvolu za ovu radnju.';
  if (status === 404) return 'Lokacija nije pronađena.';
  if (status === 400) return 'Proveri unete podatke.';
  return 'Servis nije dostupan. Pokušaj ponovo.';
}
export function LocationsPage() {
  const { id } = useParams();
  return (
    <section className="spots">
      <Content key={id} id={id} />
    </section>
  );
}
function Content({ id }: { id: string | undefined }) {
  const navigate = useNavigate();
  const [user, setUser] = useState<PublicUser>();
  const [rows, setRows] = useState<Spot[]>([]);
  const [item, setItem] = useState<Spot>();
  const [error, setError] = useState('');
  const [edit, setEdit] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const create = id === 'new';
  useEffect(() => {
    const active = () => !controller.signal.aborted;
    const controller = new AbortController();
    async function load() {
      const me = await getMe();
      if (!active()) return;
      if (!me.ok) {
        setError(message(me.status));
        return;
      }
      if (!id) {
        const result = await requestJson(api, collection);
        if (!active()) return;
        if (!result.ok) {
          setError(message(result.status));
          return;
        }
        setRows(result.data);
      } else if (!create) {
        const result = await requestJson(api + '/' + encodeURIComponent(id), decode);
        if (!active()) return;
        if (!result.ok) {
          setError(message(result.status));
          return;
        }
        setItem(result.data);
      }
      setUser(me.data);
    }
    void load();
    return () => {
      controller.abort();
    };
  }, [id, create]);
  if (!user)
    return error ? (
      <p role="alert">
        {error} <Link to="/">Početna</Link>
      </p>
    ) : (
      <p role="status">Učitavanje…</p>
    );
  const author = user.role === 'author';
  const back = <Link to="/locations">← Sve lokacije</Link>;
  if (!id)
    return (
      <>
        <div className="spot-bar">
          <h1>Ribolovne lokacije</h1>
          {author && (
            <Link className="primary-button" to="/locations/new">
              + Nova lokacija
            </Link>
          )}
        </div>
        {rows.length === 0 && <p>Još nema objavljenih lokacija.</p>}
        <div className="spot-grid">
          {rows.map((row) => (
            <Link className="spot-card" key={row.id} to={'/locations/' + row.id}>
              {row.image_key && <Photo key={row.image_key} id={row.id} />}
              <small>
                {row.water_type} · {display(row, 'difficulty')}
              </small>
              <h2>{row.name}</h2>
              <p>{display(row, 'target_fish')}</p>
              <span>
                {row.season} · {row.time_of_day}
              </span>
            </Link>
          ))}
        </div>
      </>
    );
  const owner = author && item?.author_id === user.id;
  async function save(form: HTMLFormElement) {
    const data = new FormData(form);
    const body: Record<string, unknown> = {};
    for (const k of keys) {
      const entry = data.get(k);
      const text = typeof entry === 'string' ? entry.trim() : '';
      const parts = text
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      if (
        (!text && k !== 'tags') ||
        (listField(k) &&
          (parts.some((s) => s.length > 80) || (k === 'target_fish' && !parts.length)))
      ) {
        setError('Proveri polje „' + fields[k] + '”.');
        return;
      }
      body[k] = listField(k) ? parts : numeric(k) ? Number(text) : text;
    }
    const file = form.querySelector<HTMLInputElement>('input[type=file]')?.files?.[0];
    const removing = data.has('remove_image');
    const multipart = new FormData();
    multipart.set('payload', JSON.stringify(body));
    if (file instanceof File && file.name) {
      const problem = validateImage(file);
      if (problem || removing) {
        setError(problem ?? 'Izaberi zamenu ili uklanjanje slike.');
        return;
      }
      multipart.set('image', file);
    }
    if (removing) multipart.set('remove_image', 'true');
    setBusy(true);
    const result = await requestJson(item ? api + '/' + item.id : api, decode, {
      method: item ? 'PATCH' : 'POST',
      ...(removing || multipart.has('image')
        ? { body: multipart }
        : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    });
    setBusy(false);
    if (!result.ok) {
      setError(message(result.status));
      return;
    }
    setError('');
    setEdit(false);
    setItem(result.data);
    if (create) void navigate('/locations/' + result.data.id, { replace: true });
  }
  async function remove(row: Spot) {
    setBusy(true);
    const result = await requestJson(
      api + '/' + row.id,
      (v) =>
        v && typeof v === 'object' && 'deleted' in v && v.deleted === true ? true : undefined,
      { method: 'DELETE' },
    );
    setBusy(false);
    if (result.ok) void navigate('/locations', { replace: true });
    else setError(message(result.status));
  }
  if (create && !author)
    return (
      <>
        {back}
        <p role="alert">Samo autori mogu dodati lokaciju.</p>
      </>
    );
  const alert = error && <p role="alert">{error}</p>;
  if (create || edit)
    return (
      <>
        {back}
        <h1>{create ? 'Nova lokacija' : 'Izmena lokacije'}</h1>
        <form
          className="spot-card"
          onSubmit={(e) => {
            e.preventDefault();
            void save(e.currentTarget);
          }}
        >
          <div className="spot-fields">
            {keys.map((k) => {
              const initial = item?.[k];
              const value = Array.isArray(initial) ? initial.join(', ') : initial;
              const bound = bounds[k];
              return (
                <label key={k}>
                  {fields[k]}
                  {listField(k) &&
                    (k === 'tags' ? ' (opciono, odvoji zarezom)' : ' (odvoji zarezom)')}
                  {k === 'difficulty' ? (
                    <select name={k} defaultValue={value}>
                      {Object.entries(levels).map(([key, label]) => (
                        <option key={key} value={key}>
                          {label}
                        </option>
                      ))}
                    </select>
                  ) : k === 'technique' ? (
                    <textarea name={k} required maxLength={4000} defaultValue={value} />
                  ) : (
                    <input
                      name={k}
                      defaultValue={value}
                      required={k !== 'tags'}
                      type={numeric(k) ? 'number' : 'text'}
                      min={bound ? -bound : numeric(k) ? 1 : undefined}
                      max={bound ?? (numeric(k) ? 2147483647 : undefined)}
                      step={bound ? 'any' : undefined}
                      maxLength={listField(k) ? undefined : (limits[k] ?? 4000)}
                    />
                  )}
                </label>
              );
            })}
          </div>
          <label>
            Slika lokacije (PNG, JPEG ili WEBP do 1 MB)
            <input name="image" type="file" accept="image/png,image/jpeg,image/webp" />
          </label>
          {item?.image_key && (
            <label>
              <input type="checkbox" name="remove_image" />
              Ukloni sliku
            </label>
          )}
          {alert}
          <div className="spot-bar">
            <button className="primary-button" disabled={busy}>
              Sačuvaj
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setError('');
                if (create) void navigate('/locations');
                else setEdit(false);
              }}
            >
              Otkaži
            </button>
          </div>
        </form>
      </>
    );
  if (!item) return null;
  const row = item;
  return (
    <>
      {back}
      <div className="spot-bar">
        <h1>{row.name}</h1>
        {owner && (
          <>
            <button
              className="primary-button"
              onClick={() => {
                setEdit(true);
              }}
              disabled={busy}
            >
              Izmeni
            </button>
            <button
              disabled={busy}
              onClick={() => {
                setConfirming(true);
              }}
            >
              Obriši
            </button>
          </>
        )}
      </div>
      {alert}
      {confirming && (
        <div className="spot-bar" role="group" aria-label="Potvrda brisanja">
          Obrisati lokaciju „{row.name}”?{' '}
          <button disabled={busy} onClick={() => void remove(row)}>
            Potvrdi brisanje
          </button>
          <button
            disabled={busy}
            onClick={() => {
              setConfirming(false);
            }}
          >
            Odustani
          </button>
        </div>
      )}
      {row.image_key && <Photo key={row.image_key} id={row.id} />}
      <dl className="spot-card spot-fields">
        {keys.slice(1).map((k) => (
          <div key={k}>
            <dt>{fields[k]}</dt>
            <dd>{display(row, k) ?? '—'}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
