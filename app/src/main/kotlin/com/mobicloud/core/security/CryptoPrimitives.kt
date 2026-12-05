package com.mobicloud.core.security

import com.mobicloud.domain.models.WrappedFileMasterKey
import java.security.KeyFactory
import java.security.spec.ECGenParameterSpec
import java.security.SecureRandom
import java.security.KeyPairGenerator
import java.security.PrivateKey
import java.security.spec.X509EncodedKeySpec
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Primitives cryptographiques partagées par [FileEnvelopeCipher] (chiffrer-puis-encoder) et
 * [com.mobicloud.domain.usecase.m08_m09_erasure_coding.AssembleDownloadedFileUseCase]
 * (lecture des deux formats).
 *
 * `hkdfSha256` reste dans [HkdfSha256.kt] (impl existante RFC 5869). Ce fichier
 * regroupe l'enveloppe ECIES de la `fileMasterKey` (wrap / unwrap).
 */

/**
 * Données associées d'une enveloppe v2 : lient la `fileMasterKey` chiffrée au fichier et à la
 * clé éphémère. Une enveloppe recopiée sous l'entrée de catalogue d'un autre fichier ne se
 * déchiffre pas.
 *
 * Ce lien ne prouve pas qui a fait l'enveloppe (ECIES sans authentification de l'émetteur :
 * n'importe qui peut chiffrer une clé pour une clé publique). L'intégrité du fichier reste
 * assurée par l'AAD du chiffré et par la vérification SHA-256 du clair à la lecture.
 */
internal fun wrapAad(fileId: String, ephemeralPublicKeyBytes: ByteArray): ByteArray =
    "mobicloud|fmk-wrap|v2|${fileId.lowercase()}|".toByteArray(Charsets.UTF_8) + ephemeralPublicKeyBytes

/**
 * Story 6.3 — déchiffre la `fileMasterKey` (32 octets) wrappée via ECIES.
 *
 * @param fileId identifiant du fichier (SHA-256 hex du clair) ; utilisé comme AAD pour une
 *   enveloppe v2, ignoré pour une enveloppe v1 (antérieure, sans AAD).
 * @throws java.security.GeneralSecurityException si la clé privée est incorrecte, si le
 * payload AES-GCM est corrompu ou si l'enveloppe v2 appartient à un autre fichier.
 */
internal fun unwrapFileMasterKey(
    wrapped: WrappedFileMasterKey,
    recipientPrivateKey: PrivateKey,
    fileId: String
): ByteArray {
    if (wrapped.version != WrappedFileMasterKey.VERSION_LEGACY &&
        wrapped.version != WrappedFileMasterKey.VERSION_BOUND
    ) {
        throw java.security.GeneralSecurityException("version d'enveloppe inconnue: ${wrapped.version}")
    }
    val ephemeralPublicKey = KeyFactory.getInstance("EC")
        .generatePublic(X509EncodedKeySpec(wrapped.ephemeralPublicKeyBytes))

    val sharedSecret = KeyAgreement.getInstance("ECDH").apply {
        init(recipientPrivateKey)
        doPhase(ephemeralPublicKey, true)
    }.generateSecret()

    val wrappingKey = hkdfSha256(ikm = sharedSecret, info = "ecies_key".toByteArray())
    try {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(
                Cipher.DECRYPT_MODE,
                SecretKeySpec(wrappingKey, "AES"),
                GCMParameterSpec(128, wrapped.iv)
            )
            if (wrapped.version == WrappedFileMasterKey.VERSION_BOUND) {
                updateAAD(wrapAad(fileId, wrapped.ephemeralPublicKeyBytes))
            }
        }
        return cipher.doFinal(wrapped.encryptedKey)
    } finally {
        sharedSecret.fill(0)
        wrappingKey.fill(0)
    }
}

/**
 * Chiffre la `fileMasterKey` pour [recipientPublicKeyBytes] (ECIES : ECDH éphémère P-256,
 * HKDF-SHA256 "ecies_key", AES-256-GCM), enveloppe v2 liée à [fileId] par l'AAD ([wrapAad]).
 */
internal fun wrapFileMasterKey(
    fileMasterKey: ByteArray,
    recipientPublicKeyBytes: ByteArray,
    fileId: String,
    secureRandom: SecureRandom
): WrappedFileMasterKey {
    val ephemeralKeyPair = KeyPairGenerator.getInstance("EC").apply {
        initialize(ECGenParameterSpec("secp256r1"), secureRandom)
    }.generateKeyPair()

    val recipientPublicKey = KeyFactory.getInstance("EC")
        .generatePublic(X509EncodedKeySpec(recipientPublicKeyBytes))

    val sharedSecret = KeyAgreement.getInstance("ECDH").apply {
        init(ephemeralKeyPair.private)
        doPhase(recipientPublicKey, true)
    }.generateSecret()

    val wrappingKey = hkdfSha256(ikm = sharedSecret, info = "ecies_key".toByteArray())
    try {
        val iv = ByteArray(12).also { secureRandom.nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, SecretKeySpec(wrappingKey, "AES"), GCMParameterSpec(128, iv))
            updateAAD(wrapAad(fileId, ephemeralKeyPair.public.encoded))
        }
        return WrappedFileMasterKey(
            ephemeralPublicKeyBytes = ephemeralKeyPair.public.encoded,
            iv = iv,
            encryptedKey = cipher.doFinal(fileMasterKey),
            version = WrappedFileMasterKey.VERSION_BOUND
        )
    } finally {
        sharedSecret.fill(0)
        wrappingKey.fill(0)
    }
}

/**
 * Vrai si [publicKeyX509] est la clé publique de [privateKey] : une clé aléatoire enveloppée pour
 * la clé publique doit se rouvrir avec la clé privée. Utilisé avant d'importer une paire de clés
 * de chiffrement depuis un code de récupération.
 */
internal fun encryptionKeyPairMatches(
    privateKey: PrivateKey,
    publicKeyX509: ByteArray,
    secureRandom: SecureRandom = SecureRandom()
): Boolean = runCatching {
    val probe = ByteArray(32).also { secureRandom.nextBytes(it) }
    val wrapped = wrapFileMasterKey(probe, publicKeyX509, KEY_PAIR_PROBE_FILE_ID, secureRandom)
    unwrapFileMasterKey(wrapped, privateKey, KEY_PAIR_PROBE_FILE_ID).contentEquals(probe)
}.getOrDefault(false)

/** Identifiant fictif de la sonde de cohérence de paire (jamais un vrai fichier). */
private const val KEY_PAIR_PROBE_FILE_ID = "mobicloud-key-pair-probe"
