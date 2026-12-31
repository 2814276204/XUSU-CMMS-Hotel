import re

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 1024


def validate_password_strength(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"密码长度至少 {MIN_PASSWORD_LENGTH} 位")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"密码长度不能超过 {MAX_PASSWORD_LENGTH} 位")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("密码需同时包含字母和数字")
    return password


def validate_password_for_email(password: str, email: str) -> str:
    validate_password_strength(password)
    if password.strip().lower() == email.strip().lower():
        raise ValueError("密码不能与邮箱相同")
    return password
