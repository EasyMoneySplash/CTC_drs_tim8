import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { afterEach, expect, it, vi } from 'vitest';

import { App } from '../../App';

import { clearAuthSession, setAuthSession } from '../../shared/auth-session';

const user = {
  id: '6f1c9f5e-3f43-4f3e-9d43-0b7d6f2a1c11',
  first_name: 'Pera',
  last_name: 'Perić',
  email: 'pera@example.com',
  date_of_birth: '2000-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Bulevar oslobođenja',
  street_number: '12a',
  profile_image_key: null,
  role: 'angler',
  created_at: '2026-12-22T10:30:00+00:00',
};
const spot = {
  id: 'lake',
  author_id: user.id,
  name: 'Dunav',
  latitude: 45,
  longitude: 19,
  water_type: 'reka',
  season: 'leto',
  time_of_day: 'jutro',
  duration_minutes: 60,
  angler_count: 2,
  equipment: 'štap',
  bait: 'glista',
  technique: 'dubinski',
  tags: [],
  target_fish: ['som'],
  difficulty: 'beginner',
};
function openPage(path: string, role = 'author', owner = user.id, status = 200) {
  const fetcher = vi.fn((url: string, init?: RequestInit) => {
    const row = { ...spot, author_id: owner };
    const body =
      url === '/api/users/me'
        ? { ...user, role }
        : init?.method === 'DELETE'
          ? { deleted: true }
          : url === '/api/locations' && !init?.method
            ? { locations: [row] }
            : row;
    return Promise.resolve(Response.json(body, { status: url === '/api/users/me' ? 200 : status }));
  });
  vi.stubGlobal('fetch', fetcher);
  setAuthSession('token', 600);
  window.history.replaceState({}, '', path);
  render(<App />);
  return fetcher;
}
afterEach(() => {
  cleanup();
  clearAuthSession();
});
it('opens a card and hides controls for a different author', async () => {
  openPage('/locations', 'author', 'other');
  await userEvent.click(await screen.findByText('Dunav'));
  expect(await screen.findByText('dubinski')).toBeVisible();
  expect(screen.queryByText('Izmeni')).toBeNull();
  expect(screen.queryByText('Obriši')).toBeNull();
});
it('blocks creation by anglers', async () => {
  openPage('/locations/new', 'angler');
  expect(await screen.findByRole('alert')).toHaveTextContent('Samo autori');
});
it('reports missing locations', async () => {
  openPage('/locations/lake', 'author', user.id, 404);
  expect(await screen.findByRole('alert')).toHaveTextContent('nije pronađena');
});
it('validates, saves and confirms deletion', async () => {
  const fetcher = openPage('/locations/lake');
  const click = async (label: string) => userEvent.click(await screen.findByText(label));
  await click('Izmeni');
  await click('Otkaži');
  await click('Izmeni');
  const name = screen.getByLabelText('Naziv lokacije');
  fireEvent.change(name, { target: { value: '   ' } });
  await click('Sačuvaj');
  expect(await screen.findByRole('alert')).toHaveTextContent('Naziv');
  fireEvent.change(name, { target: { value: 'Tisa' } });
  await click('Sačuvaj');
  await click('Obriši');
  await click('Odustani');
  await click('Obriši');
  await click('Potvrdi brisanje');
  expect(await screen.findByText('Ribolovne lokacije')).toBeVisible();
  expect(fetcher.mock.calls.map(([, init]) => init?.method)).toEqual(
    expect.arrayContaining(['PATCH', 'DELETE']),
  );
});
it('posts a new location', async () => {
  const fetcher = openPage('/locations/new');
  const submit = await screen.findByText('Sačuvaj');
  for (const input of document.querySelectorAll('input:not([type=file]),textarea')) {
    const key = input.getAttribute('name') as keyof typeof spot;
    fireEvent.change(input, { target: { value: String(spot[key]) } });
  }
  await userEvent.click(submit);
  expect(await screen.findByText('dubinski')).toBeVisible();
  expect(fetcher.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true);
});

it('sends a photo with an edit and renders the saved image', async () => {
  const fetcher = openPage('/locations/lake');
  await userEvent.click(await screen.findByText('Izmeni'));
  const file = new File(['test'], 'reka.png', { type: 'image/png' });
  await userEvent.upload(screen.getByLabelText(/Slika lokacije/), file);
  const create = vi.fn(() => 'blob:test');
  vi.stubGlobal(
    'URL',
    class extends URL {
      static override createObjectURL = create;
      static override revokeObjectURL = vi.fn();
    },
  );
  fetcher.mockResolvedValueOnce(Response.json({ ...spot, image_key: 'new' }));
  await userEvent.click(screen.getByText('Sačuvaj'));
  expect(await screen.findByRole('img')).toHaveAttribute('src', 'blob:test');
  const body = fetcher.mock.calls.find(([, init]) => init?.method === 'PATCH')?.[1]?.body;
  expect(body).toBeInstanceOf(FormData);
  expect((body as FormData).has('image')).toBe(true);
  await userEvent.click(screen.getByText('Izmeni'));
  await userEvent.click(screen.getByLabelText('Ukloni sliku'));
  await userEvent.click(screen.getByText('Sačuvaj'));
  expect(await screen.findByText('Izmeni')).toBeVisible();
  expect(screen.queryByRole('img')).toBeNull();
});
