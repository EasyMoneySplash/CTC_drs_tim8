import { describe, expect, it } from 'vitest';

import {
  isGender,
  isValidDateOfBirth,
  isValidEmail,
  utcToday,
  validateRegistration,
} from './user-validation';
import type { RegistrationInput } from './user-validation';

const TODAY = '2026-12-22';

const validInput: RegistrationInput = {
  firstName: 'Pera',
  lastName: 'Perić',
  email: 'pera@example.com',
  password: 'ExamplePassword123!',
  dateOfBirth: '2000-05-17',
  gender: 'male',
  country: 'Srbija',
  street: 'Bulevar oslobođenja',
  streetNumber: '12a',
};

describe('user validation', () => {
  it('accepts valid registration data', () => {
    expect(validateRegistration(validInput, validInput.password, TODAY)).toBeNull();
  });

  it('uses the current date by default', () => {
    expect(validateRegistration(validInput, validInput.password)).toBeNull();
  });

  it.each(['firstName', 'lastName', 'country', 'street', 'streetNumber'] as const)(
    'requires %s',
    (field) => {
      expect(
        validateRegistration({ ...validInput, [field]: '   ' }, validInput.password, TODAY),
      ).toBe('Popuni sva obavezna polja.');
    },
  );

  it('rejects too long values', () => {
    expect(
      validateRegistration(
        { ...validInput, firstName: 'a'.repeat(101) },
        validInput.password,
        TODAY,
      ),
    ).toBe('Popuni sva obavezna polja.');
  });

  it('rejects an invalid email', () => {
    expect(validateRegistration({ ...validInput, email: 'pera' }, validInput.password, TODAY)).toBe(
      'Unesi ispravnu email adresu.',
    );
  });

  it.each(['short', 'a'.repeat(1025)])('rejects an invalid password length', (password) => {
    expect(validateRegistration({ ...validInput, password }, password, TODAY)).toBe(
      'Lozinka mora imati najmanje 8 karaktera.',
    );
  });

  it('rejects a different password confirmation', () => {
    expect(validateRegistration(validInput, 'OtherPassword123!', TODAY)).toBe(
      'Lozinke se ne poklapaju.',
    );
  });

  it('rejects an invalid date of birth', () => {
    expect(
      validateRegistration(
        { ...validInput, dateOfBirth: '2999-01-01' },
        validInput.password,
        TODAY,
      ),
    ).toBe('Unesi ispravan datum rođenja.');
  });

  it('requires gender', () => {
    expect(validateRegistration({ ...validInput, gender: '' }, validInput.password, TODAY)).toBe(
      'Izaberi pol.',
    );
  });

  it.each([
    ['pera@example.com', true],
    [' Pera@Example.com ', true],
    ['', false],
    ['pera', false],
    ['pera@', false],
    ['@example.com', false],
    ['pera@example', false],
    ['pera@@example.com', false],
    ['pera@.example.com', false],
    ['pera@example.com.', false],
    ['pe ra@example.com', false],
    [`${'a'.repeat(250)}@example.com`, false],
  ])('validates email %s', (email, expected) => {
    expect(isValidEmail(email)).toBe(expected);
  });

  it.each([
    ['2000-05-17', true],
    ['1900-01-01', true],
    [TODAY, true],
    ['1899-12-31', false],
    ['2026-12-23', false],
    ['2000-02-30', false],
    ['2000-13-01', false],
    ['2000-5-17', false],
    ['', false],
  ])('validates date of birth %s', (value, expected) => {
    expect(isValidDateOfBirth(value, TODAY)).toBe(expected);
  });

  it.each([
    ['male', true],
    ['female', true],
    ['other', true],
    ['Male', false],
    ['', false],
  ])('validates gender %s', (value, expected) => {
    expect(isGender(value)).toBe(expected);
  });

  it('formats the current UTC date', () => {
    expect(utcToday()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
