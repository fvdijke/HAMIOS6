# PyInstaller runtime hook (macOS/Linux): HTTPS-certificaten meeleveren.
#
# Python van python.org op macOS heeft geen eigen root-certificaten, en op Linux
# zoekt de meegeleverde OpenSSL ze op het pad van de bouwmachine (dat op Fedora,
# Arch enz. anders is). Zonder dit mislukt in de gebouwde app elke download met
# CERTIFICATE_VERIFY_FAILED. De Windows-build gebruikt de Windows-certificaatopslag
# en heeft dit niet nodig.
import os

if not os.environ.get("SSL_CERT_FILE"):
    try:
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except Exception:
        pass
