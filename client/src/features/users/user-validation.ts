export const GENDERS = [
  { value: 'male', label: 'Muški' },
  { value: 'female', label: 'Ženski' },
  { value: 'other', label: 'Drugo' },
] as const;

export type Gender = (typeof GENDERS)[number]['value'];

export const LIMITS = {
  name: 100,
  email: 254,
  passwordMin: 8,
  passwordMax: 1024,
  country: 100,
  street: 200,
  streetNumber: 32,
} as const;

export const MIN_DATE_OF_BIRTH = '1900-01-01';

export interface RegistrationInput {
  firstName: string;
  lastName: string;
  email: string;
  password: string;
  dateOfBirth: string;
  gender: string;
  country: string;
  street: string;
  streetNumber: string;
}

export function utcToday(): string {
  return new Date().toISOString().slice(0, 10);
}

export function isGender(value: string): value is Gender {
  return GENDERS.some((gender) => gender.value === value);
}

export function isValidEmail(value: string): boolean {
  const email = value.trim().toLowerCase();
  const parts = email.split('@');

  if (parts.length !== 2 || email.length > LIMITS.email || /\s/.test(email)) {
    return false;
  }

  const [local = '', domain = ''] = parts;

  return local !== '' && domain.includes('.') && !domain.startsWith('.') && !domain.endsWith('.');
}

export function isValidDateOfBirth(value: string, today: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }

  const parsed = new Date(`${value}T00:00:00Z`);

  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    return false;
  }

  return value >= MIN_DATE_OF_BIRTH && value <= today;
}

function isFilled(value: string, maxLength: number): boolean {
  const trimmed = value.trim();

  return trimmed !== '' && trimmed.length <= maxLength;
}

export type ProfileInput = Omit<RegistrationInput, 'password'>;

export const MAX_IMAGE_BYTES = 1024 * 1024;

export const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp'] as const;

export function validateProfile(input: ProfileInput, today: string = utcToday()): string | null {
  if (
    !isFilled(input.firstName, LIMITS.name) ||
    !isFilled(input.lastName, LIMITS.name) ||
    !isFilled(input.country, LIMITS.country) ||
    !isFilled(input.street, LIMITS.street) ||
    !isFilled(input.streetNumber, LIMITS.streetNumber)
  ) {
    return 'Popuni sva obavezna polja.';
  }

  if (!isValidEmail(input.email)) {
    return 'Unesi ispravnu email adresu.';
  }

  if (!isValidDateOfBirth(input.dateOfBirth, today)) {
    return 'Unesi ispravan datum rođenja.';
  }

  if (!isGender(input.gender)) {
    return 'Izaberi pol.';
  }

  return null;
}

export function validateNewPassword(password: string, confirmation: string): string | null {
  if (password.length < LIMITS.passwordMin || password.length > LIMITS.passwordMax) {
    return `Lozinka mora imati najmanje ${String(LIMITS.passwordMin)} karaktera.`;
  }

  if (password !== confirmation) {
    return 'Lozinke se ne poklapaju.';
  }

  return null;
}

export function validateRegistration(
  input: RegistrationInput,
  passwordConfirmation: string,
  today: string = utcToday(),
): string | null {
  return validateProfile(input, today) ?? validateNewPassword(input.password, passwordConfirmation);
}

export function validateImage(file: File): string | null {
  if (!IMAGE_TYPES.some((type) => type === file.type)) {
    return 'Slika mora biti PNG, JPEG ili WEBP.';
  }

  if (file.size === 0 || file.size > MAX_IMAGE_BYTES) {
    return 'Slika može imati najviše 1 MB.';
  }

  return null;
}
