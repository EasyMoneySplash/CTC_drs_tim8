import { GENDERS, LIMITS, MIN_DATE_OF_BIRTH, utcToday } from './user-validation';
import type { ProfileInput } from './user-validation';

interface ProfileFieldsProps {
  idPrefix: string;
  value: ProfileInput;
  disabled: boolean;
  onChange: (field: keyof ProfileInput, value: string) => void;
}

export function ProfileFields({ idPrefix, value, disabled, onChange }: ProfileFieldsProps) {
  return (
    <>
      <label htmlFor={`${idPrefix}-first-name`}>Ime</label>
      <input
        id={`${idPrefix}-first-name`}
        autoComplete="given-name"
        value={value.firstName}
        onChange={(event) => {
          onChange('firstName', event.target.value);
        }}
        maxLength={LIMITS.name}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-last-name`}>Prezime</label>
      <input
        id={`${idPrefix}-last-name`}
        autoComplete="family-name"
        value={value.lastName}
        onChange={(event) => {
          onChange('lastName', event.target.value);
        }}
        maxLength={LIMITS.name}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-email`}>Email adresa</label>
      <input
        id={`${idPrefix}-email`}
        type="email"
        autoComplete="email"
        placeholder="korisnik@example.com"
        value={value.email}
        onChange={(event) => {
          onChange('email', event.target.value);
        }}
        maxLength={LIMITS.email}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-date-of-birth`}>Datum rođenja</label>
      <input
        id={`${idPrefix}-date-of-birth`}
        type="date"
        autoComplete="bday"
        value={value.dateOfBirth}
        onChange={(event) => {
          onChange('dateOfBirth', event.target.value);
        }}
        min={MIN_DATE_OF_BIRTH}
        max={utcToday()}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-gender`}>Pol</label>
      <select
        id={`${idPrefix}-gender`}
        value={value.gender}
        onChange={(event) => {
          onChange('gender', event.target.value);
        }}
        disabled={disabled}
        required
      >
        <option value="">Izaberi...</option>

        {GENDERS.map((gender) => (
          <option key={gender.value} value={gender.value}>
            {gender.label}
          </option>
        ))}
      </select>

      <label htmlFor={`${idPrefix}-country`}>Država</label>
      <input
        id={`${idPrefix}-country`}
        autoComplete="country-name"
        value={value.country}
        onChange={(event) => {
          onChange('country', event.target.value);
        }}
        maxLength={LIMITS.country}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-street`}>Ulica</label>
      <input
        id={`${idPrefix}-street`}
        autoComplete="address-line1"
        value={value.street}
        onChange={(event) => {
          onChange('street', event.target.value);
        }}
        maxLength={LIMITS.street}
        disabled={disabled}
        required
      />

      <label htmlFor={`${idPrefix}-street-number`}>Broj</label>
      <input
        id={`${idPrefix}-street-number`}
        value={value.streetNumber}
        onChange={(event) => {
          onChange('streetNumber', event.target.value);
        }}
        maxLength={LIMITS.streetNumber}
        disabled={disabled}
        required
      />
    </>
  );
}
