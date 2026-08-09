from __future__ import annotations
import ipaddress
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

DATA_DIR = Path(os.getenv("WEB_DATA_DIR", "/data"))
TLS_DIR = DATA_DIR / "tls"
CA_KEY = TLS_DIR / "network-sentinel-ca.key"
CA_CERT = TLS_DIR / "network-sentinel-ca.crt"
SERVER_KEY = TLS_DIR / "network-sentinel.key"
SERVER_CERT = TLS_DIR / "network-sentinel.crt"
HOSTS = [x.strip() for x in os.getenv("WEB_TLS_HOSTS", "192.168.10.150,CeccaNAS").split(",") if x.strip()]


def write_private(path: Path, key) -> None:
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    path.chmod(0o600)


def write_cert(path: Path, cert) -> None:
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    path.chmod(0o644)


def main() -> None:
    TLS_DIR.mkdir(parents=True, exist_ok=True)
    TLS_DIR.chmod(0o700)
    if SERVER_KEY.exists() and SERVER_CERT.exists() and CA_CERT.exists():
        return
    now = datetime.now(timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Network Sentinel H24 Local CA")])
    ca_cert = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=3650)).add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False, content_commitment=False, data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True).sign(ca_key, hashes.SHA256()))
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    sans = []
    for host in HOSTS:
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(host)))
        except ValueError:
            sans.append(x509.DNSName(host))
    common = HOSTS[0] if HOSTS else "Network Sentinel"
    server_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common)])
    server_cert = (x509.CertificateBuilder().subject_name(server_name).issuer_name(ca_name).public_key(server_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=825)).add_extension(x509.SubjectAlternativeName(sans), critical=False).add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True).add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False).sign(ca_key, hashes.SHA256()))
    write_private(CA_KEY, ca_key); write_cert(CA_CERT, ca_cert); write_private(SERVER_KEY, server_key); write_cert(SERVER_CERT, server_cert)

if __name__ == "__main__":
    main()
