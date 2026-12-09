"""Exercise the real TLS verifier in memory with a temporary test-only CA."""

import shutil
import ssl
import subprocess
from pathlib import Path

import pytest

from supportiq.diagnostic_tls import verified_context


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    openssl = shutil.which("openssl")
    if openssl is None and (git := shutil.which("git")) is not None:
        # Git for Windows ships OpenSSL alongside its other executables.
        openssl = Path(git).parent.parent / "mingw64" / "bin" / "openssl.exe"
    if not openssl:
        pytest.fail("OpenSSL is required for diagnostic TLS fixtures")
    folder = tmp_path_factory.mktemp("diagnostic-tls")
    config = folder / "tests.cnf"
    config.write_text(
        "[req]\ndistinguished_name=dn\n[dn]\n"
        "[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
        "[match]\nsubjectAltName=DNS:edge.supportiq-fixture.org\n"
        "[wrong]\nsubjectAltName=DNS:elsewhere.supportiq-fixture.org\n",
        encoding="ascii",
    )

    def run(*arguments):
        result = subprocess.run(
            [openssl, *arguments],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            check=False,
        )
        assert result.returncode == 0, "temporary TLS fixture generation failed"

    run(
        "req",
        "-x509",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:prime256v1",
        "-noenc",
        "-days",
        "2",
        "-subj",
        "/CN=SupportIQ Fixture CA",
        "-keyout",
        "ca.key",
        "-out",
        "ca.pem",
        "-config",
        "tests.cnf",
        "-extensions",
        "ca",
    )
    run(
        "req",
        "-new",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:prime256v1",
        "-noenc",
        "-subj",
        "/CN=edge.supportiq-fixture.org",
        "-keyout",
        "server.key",
        "-out",
        "server.csr",
        "-config",
        "tests.cnf",
    )
    for label in ("match", "wrong", "cn-only"):
        extensions = (
            ["-extfile", "tests.cnf", "-extensions", label]
            if label != "cn-only"
            else []
        )
        run(
            "x509",
            "-req",
            "-in",
            "server.csr",
            "-CA",
            "ca.pem",
            "-CAkey",
            "ca.key",
            "-set_serial",
            "123",
            "-days",
            "2",
            "-out",
            f"{label}.pem",
            *extensions,
        )
    try:
        yield folder
    finally:
        (folder / "ca.key").unlink(missing_ok=True)
        (folder / "server.key").unlink(missing_ok=True)


def memory_handshake(client, server):
    client_input, client_output, server_input, server_output = (
        ssl.MemoryBIO() for _ in range(4)
    )
    client_stream = client.wrap_bio(
        client_input, client_output, server_hostname="edge.supportiq-fixture.org"
    )
    server_stream = server.wrap_bio(server_input, server_output, server_side=True)
    done = set()
    for _ in range(12):
        for stream, outgoing, destination in (
            (client_stream, client_output, server_input),
            (server_stream, server_output, client_input),
        ):
            try:
                if stream not in done:
                    stream.do_handshake()
                    done.add(stream)
            except ssl.SSLWantReadError:
                pass
            if data := outgoing.read():
                destination.write(data)
        if len(done) == 2:
            return client_stream
    pytest.fail("in-memory TLS handshake did not complete")


@pytest.mark.parametrize(
    ("certificate", "trust_ca", "ok"),
    [
        ("match", True, True),
        ("wrong", True, False),
        ("cn-only", True, False),
        ("match", False, False),
    ],
)
def test_real_tls_hostname_verification_requires_dns_san(
    certificates, certificate, trust_ca, ok
):
    client = verified_context()
    if trust_ca:
        client.load_verify_locations(cafile=str(certificates / "ca.pem"))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(
        certificates / f"{certificate}.pem", certificates / "server.key"
    )
    if ok:
        assert memory_handshake(client, server).getpeercert()["subjectAltName"] == (
            ("DNS", "edge.supportiq-fixture.org"),
        )
    else:
        with pytest.raises(ssl.SSLCertVerificationError):
            memory_handshake(client, server)
