package com.mobicloud.domain.repository

import com.mobicloud.domain.models.EncryptionIdentity
import com.mobicloud.domain.models.EncryptionKeyMaterial
import com.mobicloud.domain.models.NodeIdentity

/**
 * Interface pour la gestion de l'identité et de la sécurité du noeud,
 * isolant la couche domaine des implémentations AndroidKeyStore ou Software.
 */
interface SecurityRepository {
    
    /**
     * Récupère l'identité existante du noeud.
     * Doit retourner une erreur si aucune identité n'a encore été générée.
     */
    suspend fun getIdentity(): Result<NodeIdentity>
    
    /**
     * Génère une nouvelle paire de clés (Prive/Publique) et retourne la nouvelle identité.
     * En cas d'échec matériel (Hardware Keystore indisponible), effectue un fallback 
     * sur un chiffrement logiciel sécurisé.
     */
    suspend fun generateIdentity(): Result<NodeIdentity>

    /**
     * Signe les données passées en paramètre avec la clé privée du nœud.
     * 
     * @param data Le payload binaire à signer.
     * @return La signature au format ByteArray, ou une erreur si l'identité n'est pas encore générée.
     */
    suspend fun signData(data: ByteArray): Result<ByteArray>

    /**
     * Vérifie une signature avec la clé publique fournie.
     *
     * @param data       Le payload binaire original.
     * @param signature  La signature à vérifier.
     * @param publicKey  La clé publique de l'émetteur (ByteArray brut).
     * @return `true` si la signature est valide, `false` sinon.
     */
    suspend fun verifySignature(
        data: ByteArray,
        signature: ByteArray,
        publicKey: ByteArray
    ): Result<Boolean>

    /**
     * Story 6.3 — Retourne (ou génère au premier appel) la paire EC P-256 dédiée
     * au chiffrement ECIES.
     *
     * Distincte de [getIdentity] qui renvoie la clé Keystore hardware-backed
     * `PURPOSE_SIGN | PURPOSE_VERIFY` — incompatible avec ECDH sur API < 31.
     * La clé privée est software-managée (JCE) et stockée chiffrée via
     * `EncryptedSharedPreferences` (AndroidX Security `MasterKey`).
     *
     * Voir Story 6.3 Contrainte #1 pour la justification de ce relâchement
     * de posture (clé software vs hardware).
     */
    suspend fun getEncryptionIdentity(): Result<EncryptionIdentity>

    /**
     * Paire de clés de chiffrement (ECIES) à mettre dans un code de récupération : c'est elle
     * qui ouvre les fichiers du propriétaire. L'identité (clé de signature) n'est pas exportée :
     * elle vit dans le Keystore matériel, n'est pas extractible, et un nouveau téléphone garde
     * la sienne.
     */
    suspend fun exportEncryptionKeys(): Result<EncryptionKeyMaterial>

    /**
     * Remplace la paire de clés de chiffrement locale par [material] (restauration sur un nouveau
     * téléphone). Échoue sans rien écrire si la clé privée et la clé publique ne forment pas une
     * paire. L'identité locale n'est pas modifiée.
     */
    suspend fun importEncryptionKeys(material: EncryptionKeyMaterial): Result<Unit>
}
