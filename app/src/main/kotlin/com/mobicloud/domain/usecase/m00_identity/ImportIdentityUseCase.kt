package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.SecurityRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import javax.inject.Inject
import javax.inject.Singleton

private val lenientJson = Json { ignoreUnknownKeys = true }

/**
 * Résultat d'une restauration.
 *
 * @property restoredCatalogEntries nombre d'entrées de catalogue restaurées (0 si le code n'en
 *   contenait pas ou si leur lecture a échoué : les clés restent restaurées).
 */
data class ImportIdentityResult(val restoredCatalogEntries: Int)

/** Le code est scellé (préfixe `MC2.`) et aucune phrase de passe n'a été fournie. */
class PassphraseRequiredException :
    IllegalArgumentException("Ce code de récupération est protégé : saisissez sa phrase de passe.")

/**
 * Restauration sur un nouveau téléphone : remet la paire de clés de chiffrement et le catalogue
 * du code de récupération. **L'identité du téléphone n'est pas modifiée** : elle reste la clé du
 * Keystore matériel de ce téléphone, celle qui signe ses messages. Les fichiers redeviennent
 * lisibles, car chacun est déchiffré par la clé de chiffrement et non par l'identité.
 *
 * Limite : les fragments envoyés par l'ancien téléphone portent l'identifiant de l'ancienne
 * identité ; le nouveau téléphone peut les lire mais pas en demander la suppression aux hôtes.
 */
@Singleton
class ImportIdentityUseCase @Inject constructor(
    private val securityRepository: SecurityRepository,
    private val catalogRepository: CatalogRepository
) {
    /**
     * @param passphrase phrase de passe du code, obligatoire pour un code scellé (préfixe
     *   `MC2.`, voir [ExportIdentityUseCase]). Les anciens codes en clair restent acceptés
     *   sans phrase, pour ne pas bloquer un utilisateur qui en a noté un.
     */
    suspend operator fun invoke(code: String, passphrase: CharArray? = null): Result<ImportIdentityResult> {
        val trimmed = code.trim()
        val text = if (trimmed.startsWith(RecoveryCodeCipher.PREFIX)) {
            if (passphrase == null || passphrase.isEmpty()) {
                return Result.failure(PassphraseRequiredException())
            }
            val blob = runCatching {
                Base64.decode(trimmed.removePrefix(RecoveryCodeCipher.PREFIX), Base64.URL_SAFE)
            }.getOrElse { return Result.failure(IllegalArgumentException("Code de récupération invalide.")) }
            runCatching {
                withContext(Dispatchers.Default) { RecoveryCodeCipher.open(blob, passphrase) }
                    .toString(Charsets.UTF_8)
            }.getOrElse { return Result.failure(it) }
        } else {
            runCatching {
                Base64.decode(trimmed, Base64.URL_SAFE).toString(Charsets.UTF_8)
            }.getOrElse { return Result.failure(IllegalArgumentException("Code de récupération invalide.")) }
        }

        val decoded = runCatching { RecoveryPayload.decode(text) }
            .getOrElse { return Result.failure(it) }

        securityRepository.importEncryptionKeys(decoded.keys)
            .also { decoded.keys.wipe() }
            .getOrElse { return Result.failure(it) }

        // Catalogue : non bloquant, les clés sont déjà restaurées.
        val restored = decoded.catalogJson?.let { json ->
            runCatching {
                val entries = lenientJson.decodeFromString<List<CatalogEntry>>(json)
                entries.count { catalogRepository.insertOwnerEntry(it).isSuccess }
            }.getOrDefault(0)
        } ?: 0

        return Result.success(ImportIdentityResult(restored))
    }
}
