from pydantic import BaseModel, EmailStr, Field, field_validator
from datetime import date, datetime
from typing import Optional
from uuid import UUID
from enum import Enum
from src.util import is_impostor_name


class UserStatus(str, Enum):
    
    HOLOGRAM = "HOLOGRAM"
    CELESTIAL = "CELESTIAL"
    BIOLOGICAL = "BIOLOGICAL"


class UserCreate(BaseModel):
    
    username: str = Field(..., min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, description="Senha crua para hash")
    birth_date: date
    
    @field_validator('username')
    def validate_sacred_username(cls, v):
        if is_impostor_name(v):
            raise ValueError("Este nome cósmico possui uma frequência reservada para Entidades Celestiais. Escolha outro.")
        return v

    @field_validator('birth_date')
    def validate_age(cls, v):
        # Apenas maiores de 13 anos podem entrar na Apeiron (Lei da Internet)
        # O acesso ao Universo 9 (+18) será filtrado dinamicamente depois.
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
        if age < 13:
            raise ValueError('A entidade é muito jovem para o cosmos.')
        return v

class LoginIdentifier(BaseModel):
    
    identifier: str # email, username
    password: str


class UserResponse(BaseModel):
    
    id: UUID
    username: str
    email: EmailStr
    status: str
    created_at: datetime
    updated_at: datetime
    is_active: bool
    gravity: int

    class Config:
        from_attributes = True


class UserInternal(UserResponse):
    """Modelo usado apenas internamente, contendo dados sensíveis se necessário"""
    password_hash: str
    cpf_hash: Optional[str] = None