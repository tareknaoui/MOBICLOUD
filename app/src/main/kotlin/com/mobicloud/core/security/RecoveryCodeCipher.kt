package com.mobicloud.core.security

import java.nio.ByteBuffer
import java.nio.CharBuffer
import java.security.SecureRandom
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Chiffrement du code de récupération par une phrase de passe choisie par l'utilisateur.
 *
 * Le code de récupération contient les clés privées d'identité et de chiffrement : quiconque
 * le lit peut déchiffrer tous les fichiers du propriétaire. Il était exporté en Base64 simple
 * (affiché à l'écran, copié dans le presse-papiers, souvent capturé en image). Il est désormais
 * scellé :
 *
 *     clé  = PBKDF2-HMAC-SHA256(phrase, sel de 16 octets, [ITERATIONS], 256 bits)
 *     blob = version ‖ itérations ‖ sel ‖ nonce ‖ AES-256-GCM(clé, nonce, AAD = en-tête, charge)
 *
 * L'en-tête (version, itérations, sel, nonce) est authentifié par GCM. Une phrase fausse ou un
 * code altéré échouent au tag ([WrongPassphraseException]), sans rien révéler de la charge.
 *
 * Opère sur des octets : l'encodage texte (préfixe [PREFIX] + Base64 URL-safe) est fait par
 * l'appelant.
 */
object RecoveryCodeCipher {

    /** Préfixe des codes scellés ; un code sans ce préfixe est un ancien code en clair. */
    const val PREFIX = "MC2."

    /** Longueur minimale de la phrase de passe. */
    const val MIN_PASSPHRASE_LENGTH = 10

    /**
     * Itérations PBKDF2 (recommandation OWASP 2021 pour HMAC-SHA256) : environ une seconde sur
     * un téléphone milieu de gamme, payée une fois à l'export et une fois à l'import.
     */
    const val ITERATIONS = 310_000

    private const val VERSION: Byte = 1
    private const val SALT_BYTES = 16
    private const val NONCE_BYTES = 12
    private const val TAG_BITS = 128
    private const val HEADER_BYTES = 1 + 4 + SALT_BYTES + NONCE_BYTES

    /** Phrase de passe refusée par [requireValidPassphrase]. */
    class WeakPassphraseException(message: String) : IllegalArgumentException(message)

    /** Phrase de passe incorrecte, ou code modifié. */
    class WrongPassphraseException : IllegalArgumentException(
        "Phrase de passe incorrecte ou code de récupération altéré."
    )

    fun requireValidPassphrase(passphrase: CharArray) {
        if (passphrase.size < MIN_PASSPHRASE_LENGTH) {
            throw WeakPassphraseException(
                "La phrase de passe doit contenir au moins $MIN_PASSPHRASE_LENGTH caractères."
            )
        }
        if (passphrase.all { it == passphrase[0] }) {
            throw WeakPassphraseException("La phrase de passe ne peut pas répéter un seul caractère.")
        }
    }

    fun seal(
        payload: ByteArray,
        passphrase: CharArray,
        random: SecureRandom = SecureRandom(),
        iterations: Int = ITERATIONS
    ): ByteArray {
        requireValidPassphrase(passphrase)
        require(iterations > 0) { "iterations must be > 0" }
        val salt = ByteArray(SALT_BYTES).also { random.nextBytes(it) }
        val nonce = ByteArray(NONCE_BYTES).also { random.nextBytes(it) }
        val header = ByteBuffer.allocate(HEADER_BYTES)
            .put(VERSION).putInt(iterations).put(salt).put(nonce)
            .array()
        val key = deriveKey(passphrase, salt, iterations)
        try {
            val ciphertext = Cipher.getInstance("AES/GCM/NoPadding").run {
                init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(TAG_BITS, nonce))
                updateAAD(header)
                doFinal(payload)
            }
            return header + ciphertext
        } finally {
            key.fill(0)
        }
    }

    /**
     * @throws WrongPassphraseException phrase incorrecte ou code altéré.
     * @throws IllegalArgumentException code tronqué ou de version inconnue.
     */
    fun open(blob: ByteArray, passphrase: CharArray): ByteArray {
        require(blob.size > HEADER_BYTES + TAG_BITS / 8) { "Code de récupération tronqué." }
        val buf = ByteBuffer.wrap(blob)
        val version = buf.get()
        require(version == VERSION) { "Version de code de récupération inconnue : $version." }
        val iterations = buf.getInt()
        // Borne : un code forgé ne doit pas pouvoir bloquer le téléphone des minutes durant.
        require(iterations in 1..10_000_000) { "Code de récupération invalide." }
        val salt = ByteArray(SALT_BYTES).also { buf.get(it) }
        val nonce = ByteArray(NONCE_BYTES).also { buf.get(it) }
        val header = blob.copyOfRange(0, HEADER_BYTES)
        val ciphertext = blob.copyOfRange(HEADER_BYTES, blob.size)
        val key = deriveKey(passphrase, salt, iterations)
        try {
            return Cipher.getInstance("AES/GCM/NoPadding").run {
                init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(TAG_BITS, nonce))
                updateAAD(header)
                doFinal(ciphertext)
            }
        } catch (e: AEADBadTagException) {
            throw WrongPassphraseException()
        } finally {
            key.fill(0)
        }
    }

    private fun deriveKey(passphrase: CharArray, salt: ByteArray, iterations: Int): ByteArray {
        val password = utf8(passphrase)
        try {
            return pbkdf2HmacSha256(password, salt, iterations, 32)
        } finally {
            password.fill(0)
        }
    }

    /**
     * PBKDF2-HMAC-SHA256 (RFC 8018 §5.2), écrit à la main : la fabrique
     * « PBKDF2WithHmacSHA256 » n'existe sous Android qu'à partir de l'API 26 (minSdk = 24).
     * Le test unitaire le compare à l'implémentation de la JVM.
     */
    internal fun pbkdf2HmacSha256(password: ByteArray, salt: ByteArray, iterations: Int, keyBytes: Int): ByteArray {
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(password, "HmacSHA256")) }
        val hLen = mac.macLength
        val blocks = (keyBytes + hLen - 1) / hLen
        val out = ByteArray(blocks * hLen)
        for (i in 1..blocks) {
            mac.update(salt)
            mac.update(ByteBuffer.allocate(4).putInt(i).array())
            var u = mac.doFinal()
            val t = u.copyOf()
            repeat(iterations - 1) {
                u = mac.doFinal(u)
                for (j in t.indices) t[j] = (t[j].toInt() xor u[j].toInt()).toByte()
            }
            t.copyInto(out, (i - 1) * hLen)
        }
        return out.copyOf(keyBytes)
    }

    private fun utf8(chars: CharArray): ByteArray {
        val bb = Charsets.UTF_8.encode(CharBuffer.wrap(chars))
        val bytes = ByteArray(bb.remaining()).also { bb.get(it) }
        if (bb.hasArray()) bb.array().fill(0)
        return bytes
    }
}
