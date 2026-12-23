export const pendingRequest = {
  id: '3c1b8f0e-6a3d-4f6b-9b1e-2d4c5a6b7c8d',
  status: 'pending',
  rejection_reason: null,
  created_at: '2026-12-23T10:00:00+00:00',
  decided_at: null,
  user: {
    id: '6f1c9f5e-3f43-4f3e-9d43-0b7d6f2a1c11',
    first_name: 'Pera',
    last_name: 'Perić',
    email: 'pera@example.com',
  },
};

export const secondPendingRequest = {
  ...pendingRequest,
  id: '7d2e9a1b-4c5f-4e6a-8b7c-9d0e1f2a3b4c',
  user: {
    id: '0d9f3c2a-8b7e-4c1d-9a6f-5e4d3c2b1a00',
    first_name: 'Mika',
    last_name: 'Mikić',
    email: 'mika@example.com',
  },
};
