from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Final


logger = logging.getLogger(__name__)


class BioDriverError(Exception):
    """Base exception for the Aether Core bio-driver."""


class BioIntegrityError(BioDriverError):
    """Raised when sequence integrity checks fail (e.g., corruption detected)."""


class BioConnectionError(BioDriverError):
    """Raised when operations require an active bio-link connection."""


@dataclass(frozen=True)
class HandshakeProfile:
    """Timing profile for a dramatized hardware handshake."""

    preflight_s: float = 0.20
    key_exchange_s: float = 0.35
    attestation_s: float = 0.25
    stabilization_s: float = 0.20


class AetherBioInterface:
    """
    Mock interface for a synthetic DNA storage "bio-driver".

    This class is a simulated hardware driver designed for portfolio showcase:
    it behaves like a real driver (logging, state, integrity checks) without
    talking to actual hardware.
    """

    _NUC_MAP: Final[tuple[str, str, str, str]] = ("A", "C", "G", "T")

    def __init__(
        self,
        *,
        device_id: str = "AETHER-CORE/BDI-01",
        handshake: HandshakeProfile | None = None,
        sequence_length: int = 256,
    ) -> None:
        """
        Create a new mock bio-driver instance.

        Args:
            device_id: Human-readable identifier used in logs.
            handshake: Timing profile for the handshake sequence.
            sequence_length: Number of nucleotides returned by read_sequence.

        Raises:
            ValueError: If sequence_length is not positive.
        """
        if sequence_length <= 0:
            raise ValueError("sequence_length must be a positive integer.")

        self._device_id = device_id
        self._handshake = handshake or HandshakeProfile()
        self._sequence_length = sequence_length
        self._connected = False
        self._session_nonce: str | None = None

    @property
    def connected(self) -> bool:
        """Whether the interface is currently connected."""

        return self._connected

    def connect(self) -> None:
        """
        Simulate a cryptographic handshake with the DNA substrate.

        The method intentionally uses small sleeps to give the impression of
        staged hardware operations.

        Raises:
            BioIntegrityError: If a mock attestation step fails.
        """
        if self._connected:
            logger.info(
                "Bio-link already active (device_id=%s, session=%s).",
                self._device_id,
                self._session_nonce,
            )
            return

        logger.info("Opening bio-link (device_id=%s).", self._device_id)
        time.sleep(self._handshake.preflight_s)
        logger.debug("Preflight OK: microfluidic lanes nominal.")

        logger.info("Performing key exchange (curve=mock-x25519).")
        time.sleep(self._handshake.key_exchange_s)
        self._session_nonce = self._derive_session_nonce()
        logger.debug("Session nonce established: %s.", self._session_nonce)

        logger.info("Running substrate attestation (bio-signature=HMAC-mock).")
        time.sleep(self._handshake.attestation_s)
        if not self._attestation_ok(self._session_nonce):
            logger.error("Attestation failed: substrate integrity mismatch.")
            self._connected = False
            self._session_nonce = None
            raise BioIntegrityError("Substrate attestation failed.")

        logger.info("Stabilizing read heads (thermal + pH compensation).")
        time.sleep(self._handshake.stabilization_s)
        self._connected = True
        logger.info("Bio-link established (session=%s).", self._session_nonce)

    def read_sequence(self, address: str) -> str:
        """
        Read a mock nucleotide sequence from a logical address.

        The returned sequence is deterministic for a given address and session,
        simulating a stable storage medium. It also performs a simple integrity
        check and can raise BioIntegrityError for invalid/corrupted reads.

        Args:
            address: Logical read address (e.g., "bank:01/strand:0A/offset:1F").

        Returns:
            A nucleotide string containing only A, C, G, T.

        Raises:
            BioConnectionError: If called before connect().
            ValueError: If address is empty.
            BioIntegrityError: If the integrity check fails.
        """
        if not self._connected or not self._session_nonce:
            raise BioConnectionError("Bio-link is not established. Call connect().")

        if not address or not address.strip():
            raise ValueError("address must be a non-empty string.")

        normalized = self._normalize_address(address)
        logger.info("READ request: address=%s", normalized)
        logger.debug(
            "Read parameters: device_id=%s session=%s length=%d",
            self._device_id,
            self._session_nonce,
            self._sequence_length,
        )

        payload = self._derive_payload(normalized, self._session_nonce)
        sequence = self._bytes_to_nucleotides(payload, self._sequence_length)

        if not self._integrity_ok(normalized, self._session_nonce, sequence):
            logger.error("Integrity check failed for address=%s.", normalized)
            raise BioIntegrityError("Sequence integrity verification failed.")

        logger.info("READ complete: address=%s nucleotides=%d", normalized, len(sequence))
        logger.debug("Sequence head=%s tail=%s", sequence[:16], sequence[-16:])
        return sequence

    def _derive_session_nonce(self) -> str:
        seed = f"{self._device_id}:{time.time_ns()}".encode("utf-8")
        return hashlib.sha256(seed).hexdigest()[:16]

    def _attestation_ok(self, session_nonce: str) -> bool:
        digest = hashlib.sha256(session_nonce.encode("utf-8")).digest()
        return (digest[0] & 0b1) == 0

    def _normalize_address(self, address: str) -> str:
        return " ".join(address.strip().split()).lower()

    def _derive_payload(self, address: str, session_nonce: str) -> bytes:
        material = f"{self._device_id}|{session_nonce}|{address}".encode("utf-8")
        digest = hashlib.sha256(material).digest()
        expanded = bytearray()
        counter = 0
        while len(expanded) < 2048:
            counter_bytes = counter.to_bytes(4, "big")
            expanded.extend(hashlib.sha256(digest + counter_bytes).digest())
            counter += 1
        return bytes(expanded)

    def _bytes_to_nucleotides(self, payload: bytes, length: int) -> str:
        out: list[str] = []
        i = 0
        while len(out) < length:
            b = payload[i]
            out.append(self._NUC_MAP[(b >> 6) & 0b11])
            if len(out) >= length:
                break
            out.append(self._NUC_MAP[(b >> 4) & 0b11])
            if len(out) >= length:
                break
            out.append(self._NUC_MAP[(b >> 2) & 0b11])
            if len(out) >= length:
                break
            out.append(self._NUC_MAP[b & 0b11])
            i += 1
        return "".join(out)

    def _integrity_ok(self, address: str, session_nonce: str, sequence: str) -> bool:
        material = f"{address}|{session_nonce}|{sequence}".encode("utf-8")
        digest = hashlib.sha256(material).digest()
        return (digest[0] & 0b11) != 0b11
