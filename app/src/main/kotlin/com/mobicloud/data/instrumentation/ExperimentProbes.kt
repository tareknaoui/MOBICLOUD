package com.mobicloud.data.instrumentation

import android.util.Log
import com.mobicloud.domain.repository.NetworkServiceController
import com.mobicloud.domain.usecase.experiments.EnergyMeter
import com.mobicloud.domain.usecase.experiments.ExperimentEnvironment
import com.mobicloud.domain.usecase.experiments.ExperimentOperation
import com.mobicloud.domain.usecase.experiments.MeasurementRecord
import com.mobicloud.domain.usecase.experiments.MeasurementSink
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.security.SecureRandom
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Sondes de mesure complémentaires aux campagnes d'upload (revue de l'encadrant, R2-11 et R2-8).
 *
 * - [measureUplink] : débit montant **brut** du téléphone, hors MobiCloud (POST d'octets aléatoires
 *   vers un point de mesure HTTP), avant et après chaque série. Permet de séparer ce qui vient du
 *   lien radio de ce qui vient du protocole (anomalie des 9,5 Mbps LTE).
 * - [measureIdle] : énergie consommée pendant une fenêtre **sans transfert**, cluster formé
 *   (service actif : heartbeats, gossip, relais) ou application arrêtée (service MobiCloud arrêté).
 *   La différence des deux fenêtres est le coût énergétique de fond du protocole (gossip compris).
 *   Les deux fenêtres sont mesurées par le même instrument dans le même processus : son propre
 *   coût (échantillonnage batterie) se retrouve des deux côtés et s'annule dans la différence.
 */
@Singleton
class ExperimentProbes @Inject constructor(
    private val energyMeter: EnergyMeter,
    private val sink: MeasurementSink,
    private val environment: ExperimentEnvironment,
    private val serviceController: NetworkServiceController
) {
    private val random = SecureRandom()
    private val http = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .writeTimeout(120, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    private fun record(label: String, rep: Int, op: ExperimentOperation, bytes: Long) = MeasurementRecord(
        runId = "probe-${System.currentTimeMillis()}",
        label = label,
        repetition = rep,
        operation = op,
        timestampMs = System.currentTimeMillis(),
        deviceModel = environment.deviceModel,
        androidApi = environment.androidApi,
        networkType = environment.networkType(),
        fileBytes = bytes,
        k = 0,
        n = 0,
        wireBytes = bytes,
        hostCount = 0,
        success = false
    )

    /** [repetitions] envois de [sizeBytes] octets vers [url] ; une ligne UPLINK par envoi. */
    suspend fun measureUplink(label: String, sizeBytes: Int, repetitions: Int, url: String) {
        val mediaType = "application/octet-stream".toMediaType()
        for (rep in 1..repetitions) {
            val payload = ByteArray(sizeBytes).also { random.nextBytes(it) }
            var row = record(label, rep, ExperimentOperation.UPLINK, sizeBytes.toLong())
            val batteryStart = environment.batteryPercent()
            row = runCatching {
                withContext(Dispatchers.IO) {
                    val start = System.nanoTime()
                    http.newCall(Request.Builder().url(url).post(payload.toRequestBody(mediaType)).build()).execute().use { resp ->
                        val ms = (System.nanoTime() - start) / 1_000_000
                        if (!resp.isSuccessful) error("HTTP ${resp.code}")
                        row.copy(transferMs = ms, totalMs = ms, success = true)
                    }
                }
            }.getOrElse { row.copy(error = it.message ?: it.javaClass.simpleName) }
                .copy(batteryStartPct = batteryStart, batteryEndPct = environment.batteryPercent())
            sink.append(row)
            val mbps = if (row.success && row.transferMs > 0) "%.2f".format(sizeBytes * 8.0 / row.transferMs / 1000.0) else "-"
            Log.i(ExperimentRunner.TAG, "UPLINK $label #$rep ${row.networkType} ${sizeBytes / 1024} Ko : ${row.transferMs} ms, $mbps Mbit/s ${row.error}")
            delay(2_000)
        }
    }

    /**
     * Fenêtre de [durationMs] sans transfert. [stopService] : arrête d'abord le service MobiCloud
     * (« application fermée »), attend [SETTLE_MS] que la radio se calme, mesure, puis le redémarre.
     */
    suspend fun measureIdle(label: String, durationMs: Long, stopService: Boolean) {
        if (stopService) {
            serviceController.stopService()
            Log.i(ExperimentRunner.TAG, "IDLE $label : service MobiCloud arrêté, stabilisation ${SETTLE_MS / 1000} s")
            delay(SETTLE_MS)
        }
        try {
            val batteryStart = environment.batteryPercent()
            val started = System.currentTimeMillis()
            val (_, energy) = energyMeter.measure { delay(durationMs) }
            val elapsed = System.currentTimeMillis() - started
            sink.append(
                record(label, 1, ExperimentOperation.IDLE, 0L).copy(
                    totalMs = elapsed,
                    energy = energy,
                    batteryStartPct = batteryStart,
                    batteryEndPct = environment.batteryPercent(),
                    success = true
                )
            )
            Log.i(
                ExperimentRunner.TAG,
                "IDLE $label : ${elapsed / 1000} s, courant moyen ${energy.avgCurrentMilliAmps?.let { "%.1f".format(it) } ?: "?"} mA, " +
                    "énergie ${energy.energyMilliJoules?.let { "%.0f".format(it) } ?: "?"} mJ, en charge=${energy.wasCharging}"
            )
        } finally {
            if (stopService) {
                serviceController.startService()
                Log.i(ExperimentRunner.TAG, "IDLE $label : service MobiCloud redémarré")
            }
        }
    }

    companion object {
        /** Point de mesure du débit montant brut (accepte un POST et renvoie 200). */
        const val DEFAULT_UPLINK_URL = "https://speed.cloudflare.com/__up"
        const val SETTLE_MS = 30_000L
    }
}
