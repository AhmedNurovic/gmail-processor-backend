import os
import base64
from typing import Optional
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class SecurityService:
    """Service for handling encryption and decryption of sensitive data."""
    
    def __init__(self, encryption_key: Optional[str] = None):
        """
        Initialize the security service.
        
        Args:
            encryption_key: Optional encryption key. If not provided, will be loaded from ENCRYPTION_KEY environment variable.
        """
        if encryption_key:
            self.encryption_key = self._process_encryption_key(encryption_key)
        else:
            self.encryption_key = self._load_encryption_key()
        self.fernet = Fernet(self.encryption_key)
    
    def _process_encryption_key(self, encryption_key: str) -> bytes:
        """
        Process an encryption key string into bytes.
        
        Args:
            encryption_key: The encryption key string
            
        Returns:
            bytes: The processed encryption key
            
        Raises:
            ValueError: If the key format is invalid
        """
        try:
            # If the key is already base64 encoded (standard Fernet key length)
            if len(encryption_key) == 44:
                # Validate it's a proper base64 key by trying to decode it
                base64.urlsafe_b64decode(encryption_key)
                # Return the key as bytes for Fernet
                return encryption_key.encode('utf-8')
            else:
                # If it's a plain string, derive a key from it
                return self._derive_key_from_password(encryption_key)
        except Exception as e:
            raise ValueError(f"Invalid encryption key format: {e}")
    
    def _load_encryption_key(self) -> bytes:
        """
        Load the encryption key from environment variables.
        
        Returns:
            bytes: The encryption key as bytes
            
        Raises:
            ValueError: If ENCRYPTION_KEY environment variable is not set
        """
        encryption_key = os.getenv("ENCRYPTION_KEY")
        if not encryption_key:
            raise ValueError(
                "ENCRYPTION_KEY environment variable is not set. "
                "Please set it to a 32-byte base64-encoded string."
            )
        
        return self._process_encryption_key(encryption_key)
    
    def _derive_key_from_password(self, password: str) -> bytes:
        """
        Derive a Fernet key from a password using PBKDF2.
        
        Args:
            password: The password to derive the key from
            
        Returns:
            bytes: The derived key
        """
        # Use a fixed salt for consistency (in production, you might want to store this securely)
        salt = b"3k_jump_task_salt_2024"
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return key
    
    def encrypt_token(self, token: str) -> bytes:
        """
        Encrypt an OAuth refresh token.
        
        Args:
            token: The plain text token to encrypt
            
        Returns:
            bytes: The encrypted token
            
        Raises:
            ValueError: If the token is empty or None
        """
        if not token:
            raise ValueError("Token cannot be empty or None")
        
        try:
            encrypted_data = self.fernet.encrypt(token.encode('utf-8'))
            return encrypted_data
        except Exception as e:
            raise ValueError(f"Failed to encrypt token: {e}")
    
    def decrypt_token(self, encrypted_token: bytes) -> str:
        """
        Decrypt an OAuth refresh token.
        
        Args:
            encrypted_token: The encrypted token bytes from the database
            
        Returns:
            str: The decrypted token
            
        Raises:
            ValueError: If the encrypted token is empty, None, or invalid
        """
        if not encrypted_token:
            raise ValueError("Encrypted token cannot be empty or None")
        
        try:
            decrypted_data = self.fernet.decrypt(encrypted_token)
            return decrypted_data.decode('utf-8')
        except Exception as e:
            raise ValueError(f"Failed to decrypt token: {e}")
    
    def generate_encryption_key(self) -> str:
        """
        Generate a new encryption key for use in environment variables.
        
        Returns:
            str: A base64-encoded encryption key
        """
        key = Fernet.generate_key()
        return key.decode('utf-8')
    
    def is_valid_encryption_key(self, key: str) -> bool:
        """
        Check if a given encryption key is valid.
        
        Args:
            key: The encryption key to validate
            
        Returns:
            bool: True if the key is valid, False otherwise
        """
        try:
            # Try to create a Fernet instance with the key
            Fernet(key.encode('utf-8'))
            return True
        except Exception:
            return False


# Global security service instance
_security_service: Optional[SecurityService] = None


def get_security_service() -> SecurityService:
    """
    Get the global security service instance.
    
    Returns:
        SecurityService: The security service instance
        
    Raises:
        RuntimeError: If the security service is not initialized
    """
    global _security_service
    if _security_service is None:
        raise RuntimeError("Security service not initialized. Call init_security_service() first.")
    return _security_service


def init_security_service(encryption_key: Optional[str] = None) -> SecurityService:
    """
    Initialize the global security service.
    
    Args:
        encryption_key: Optional encryption key. If not provided, will be loaded from environment.
        
    Returns:
        SecurityService: The initialized security service
    """
    global _security_service
    _security_service = SecurityService(encryption_key)
    return _security_service


# Convenience functions for direct use
def encrypt_token(token: str) -> bytes:
    """
    Encrypt a token using the global security service.
    
    Args:
        token: The plain text token to encrypt
        
    Returns:
        bytes: The encrypted token
    """
    return get_security_service().encrypt_token(token)


def decrypt_token(encrypted_token: bytes) -> str:
    """
    Decrypt a token using the global security service.
    
    Args:
        encrypted_token: The encrypted token bytes
        
    Returns:
        str: The decrypted token
    """
    return get_security_service().decrypt_token(encrypted_token) 