"""
Production cleaning layer — the same dirt handling as the batch pipeline,
but exposed as functions that run on a single incoming order at inference time.
"""
import re
from typing import Optional, Tuple

EMAIL_TYPO_FIX = {
    'gmial.com': 'gmail.com', 'gamil.com': 'gmail.com', 'gmail.co': 'gmail.com',
    'yaho.com': 'yahoo.com', 'hotmial.com': 'hotmail.com'
}
EMAIL_REGEX = re.compile(r'^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$')


def clean_name(name: Optional[str]) -> Optional[str]:
    """Standardize a name: trim, title-case, handle blanks."""
    if not name or not str(name).strip():
        return None
    s = re.sub(r'\s+', ' ', str(name).strip()).title()
    return s


def clean_email(email: Optional[str]) -> Tuple[Optional[str], bool]:
    """Returns (cleaned_email, is_valid)."""
    if not email or not str(email).strip():
        return None, False
    s = str(email).strip().lower()
    s = re.sub(r'@+', '@', s)
    for typo, fix in EMAIL_TYPO_FIX.items():
        if s.endswith(typo):
            s = s[:-len(typo)] + fix
            break
    is_valid = bool(EMAIL_REGEX.match(s))
    return s, is_valid


def clean_phone(phone: Optional[str]) -> Tuple[Optional[str], bool]:
    """Normalize Indian phone to plain 10-digit. Returns (cleaned, is_valid)."""
    if not phone or not str(phone).strip():
        return None, False
    digits = re.sub(r'\D', '', str(phone))
    if digits.startswith('0091'):
        digits = digits[4:]
    elif digits.startswith('91') and len(digits) == 12:
        digits = digits[2:]
    is_valid = len(digits) == 10 and digits[0] in '6789'
    return digits if digits else None, is_valid


def clean_pincode(pincode: Optional[str]) -> Tuple[Optional[str], bool]:
    """Indian pincode validation. Returns (cleaned, is_valid)."""
    if not pincode or not str(pincode).strip():
        return None, False
    s = str(pincode).strip().replace('O', '0').replace('o', '0')
    s = re.sub(r'\D', '', s)
    is_valid = len(s) == 6 and s[0] in '12345678'
    return s if s else None, is_valid


def clean_device_id(device_id: str) -> str:
    """Normalize device ID — uppercase and strip."""
    return str(device_id).upper().strip()


def clean_payload(payload: dict) -> dict:
    """Apply all cleaning rules to an incoming checkout payload.
    Returns the cleaned dict with validity flags added."""
    cleaned = dict(payload)

    cleaned['first_name'] = clean_name(payload.get('first_name'))
    cleaned['last_name'] = clean_name(payload.get('last_name'))
    cleaned['name_on_payment'] = clean_name(payload.get('name_on_payment'))

    email_clean, email_valid = clean_email(payload.get('email'))
    cleaned['email'] = email_clean
    cleaned['email_valid'] = email_valid

    phone_clean, phone_valid = clean_phone(payload.get('phone'))
    cleaned['phone'] = phone_clean
    cleaned['phone_valid'] = phone_valid

    pincode_clean, pincode_valid = clean_pincode(payload.get('pincode'))
    cleaned['pincode'] = pincode_clean
    cleaned['pincode_valid'] = pincode_valid

    cleaned['device_id'] = clean_device_id(payload['device_id'])

    return cleaned
