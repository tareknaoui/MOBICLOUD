package mobicloud;

import peersim.cdsim.CDProtocol;
import peersim.config.Configuration;
import peersim.core.CommonState;
import peersim.core.Linkable;
import peersim.core.Network;
import peersim.core.Node;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Modele PeerSim du protocole DHT replique + gossip CRDT LWW de MobiCloud.
 *
 * A chaque cycle (= 2 secondes simulees), chaque noeud A contacte 'fanout' voisins B.
 * Parametre 'mode' :
 *
 *   full           echange complet des deux DHT (modele d'origine de l'article)
 *   bloom-fixed    push-pull avec le filtre d'origine : 1024 bits, k = 3, sans sel
 *   bloom-nosalt   push-pull, filtre dimensionne pour fp = 1 %, sans sel (hachage deterministe)
 *   bloom-salt     push-pull, filtre dimensionne pour fp = 1 %, sel aleatoire a chaque round
 *   bloom-salt-ae  bloom-salt + anti-entropie exacte tous les 'aeEvery' rounds recus
 *                  (= protocole v1 de GossipSyncUseCase.kt)
 *
 * Round push-pull A -> B (GossipSyncUseCase, protocole v1) :
 *   1. A -> B : BLOOM(A)
 *   2. B : D(A) = entrees de B absentes de BLOOM(A)
 *      raccourci : si rien a pousser, pas d'anti-entropie et BLOOM(B) == BLOOM(A)
 *      (memes parametres et sel) -> fin du round
 *   3. B -> A : DELTA_REQ { D(A), resume de B } ; resume = Bloom sale, ou liste exacte
 *      des cles si round d'anti-entropie
 *   4. A fusionne D(A), calcule D(B) = entrees de A absentes du resume de B
 *   5. A -> B : DELTA_RESP { D(B) } ; B fusionne
 *
 * Les cles du filtre sont versionnees (blockId | timestamp | hote), comme dans l'application.
 * Le trafic est compte en octets (hypotheses : ENTRY_BYTES par entree, KEY_BYTES par cle
 * exacte, MSG_HEADER par message) et cumule dans des compteurs lus par GossipObserver.
 */
public class MobiCloudGossipDht implements CDProtocol {

    private static final String PAR_LINKABLE = "linkable";
    private static final String PAR_FANOUT   = "fanout";
    private static final String PAR_BATTERY  = "battery";
    private static final String PAR_MODE     = "mode";
    private static final String PAR_FP       = "fp";
    private static final String PAR_AE       = "aeEvery";

    /** Taille d'une entree DHT serialisee (blockId SHA-256 hex, nodeId, timestamp, champs). */
    public static final int ENTRY_BYTES = 150;
    /** Taille d'une cle versionnee dans la liste exacte d'anti-entropie. */
    public static final int KEY_BYTES = 90;
    /** En-tete d'un message gossip (identifiants, version, horodatage, signature). */
    public static final int MSG_HEADER = 120;

    final int linkablePid;
    final int fanout;
    private final int batteryPid; // -1 si pas configure
    final String mode;
    private final double fp;
    final int aeEvery;

    // Compteurs globaux, remis a zero par GossipObserver a chaque cycle.
    public static long bytesCycle = 0;
    public static long entriesCycle = 0;
    public static long roundsCycle = 0;
    public static long bytesTotal = 0;

    /** Entree DHT modelisee : (blockId, hostNodeId, timestamp). */
    public static class DhtEntry {
        public final int hostNodeId;
        public final long timestamp;
        public DhtEntry(int hostNodeId, long timestamp) {
            this.hostNodeId = hostNodeId;
            this.timestamp = timestamp;
        }
    }

    /** DHT locale du noeud : blockId -> entry. */
    public Map<Integer, DhtEntry> dht = new HashMap<>();

    /** Nombre de BLOOM recus (declenche l'anti-entropie, comme incomingRounds). */
    long incomingRounds = 0;

    public MobiCloudGossipDht(String prefix) {
        linkablePid = Configuration.getPid(prefix + "." + PAR_LINKABLE);
        int f       = Configuration.getInt(prefix + "." + PAR_FANOUT, 2);
        // fanout = 0 -> ceil(log2 N), definition de l'algorithme 2 de l'article
        fanout      = f > 0 ? f : (int) Math.ceil(Math.log(Network.size()) / Math.log(2));
        batteryPid  = Configuration.getPid(prefix + "." + PAR_BATTERY, -1);
        mode        = Configuration.getString(prefix + "." + PAR_MODE, "full");
        fp          = Configuration.getDouble(prefix + "." + PAR_FP, 0.01);
        aeEvery     = Configuration.getInt(prefix + "." + PAR_AE, 10);
    }

    @Override
    public Object clone() {
        try {
            MobiCloudGossipDht copy = (MobiCloudGossipDht) super.clone();
            copy.dht = new HashMap<>(this.dht);
            copy.incomingRounds = 0;
            return copy;
        } catch (CloneNotSupportedException e) {
            throw new RuntimeException(e);
        }
    }

    public int fanout() {
        return fanout;
    }

    @Override
    public void nextCycle(Node node, int protocolID) {
        if (!node.isUp()) return;
        Linkable linkable = (Linkable) node.getProtocol(linkablePid);
        if (linkable.degree() == 0) return;

        for (int i = 0; i < fanout && i < linkable.degree(); i++) {
            int idx = CommonState.r.nextInt(linkable.degree());
            Node peer = linkable.getNeighbor(idx);
            if (peer == null || !peer.isUp()) continue;

            MobiCloudGossipDht peerDht = (MobiCloudGossipDht) peer.getProtocol(protocolID);
            roundsCycle++;
            if ("full".equals(mode)) {
                long b = 2L * MSG_HEADER + (long) (dht.size() + peerDht.dht.size()) * ENTRY_BYTES;
                entriesCycle += dht.size() + peerDht.dht.size();
                addBytes(b);
                mergeDht(this.dht, peerDht.dht);
                mergeDht(peerDht.dht, this.dht);
            } else {
                pushPull(this, peerDht);
            }

            if (batteryPid >= 0) {
                BatteryProtocol myBat   = (BatteryProtocol) node.getProtocol(batteryPid);
                BatteryProtocol peerBat = (BatteryProtocol) peer.getProtocol(batteryPid);
                myBat.deductSend(node);
                peerBat.deductReceive(peer);
            }
        }
    }

    // ------------------------------------------------------------------ push-pull

    boolean salted() {
        return mode.startsWith("bloom-salt");
    }

    long nextSalt() {
        if (!salted()) return 0L;
        long s;
        do { s = CommonState.r.nextLong(); } while (s == 0L);
        return s;
    }

    BloomSim build(Map<Integer, DhtEntry> d, long salt) {
        BloomSim f = "bloom-fixed".equals(mode)
            ? new BloomSim(BloomSim.MIN_BITS, 3, salt)
            : BloomSim.sized(d.size(), fp, salt);
        for (Map.Entry<Integer, DhtEntry> e : d.entrySet()) f.add(key(e.getKey(), e.getValue()));
        return f;
    }

    static BloomSim rebuildLike(BloomSim like, Map<Integer, DhtEntry> d) {
        BloomSim f = new BloomSim(like.m, like.k, like.salt);
        for (Map.Entry<Integer, DhtEntry> e : d.entrySet()) f.add(key(e.getKey(), e.getValue()));
        return f;
    }

    /** Cle versionnee blockId | timestamp | hote. */
    static long key(int blockId, DhtEntry e) {
        return ((long) blockId << 36) ^ (e.timestamp << 18) ^ (long) e.hostNodeId;
    }

    private void pushPull(MobiCloudGossipDht a, MobiCloudGossipDht b) {
        // 1. A -> B : BLOOM(A)
        BloomSim bloomA = a.build(a.dht, a.nextSalt());
        addBytes(MSG_HEADER + bloomA.wireBytes());

        // 2. B : ce qui manque a A
        List<Map.Entry<Integer, DhtEntry>> toPush = new ArrayList<>();
        for (Map.Entry<Integer, DhtEntry> e : b.dht.entrySet()) {
            if (!bloomA.mightContain(key(e.getKey(), e.getValue()))) toPush.add(e);
        }
        b.incomingRounds++;
        boolean ae = "bloom-salt-ae".equals(mode) && b.incomingRounds % aeEvery == 0;

        if (!ae && toPush.isEmpty() && rebuildLike(bloomA, b.dht).sameBits(bloomA)) {
            return; // raccourci : catalogues juges identiques
        }

        // 3. B -> A : DELTA_REQ { D(A), resume de B }
        long reqBytes = MSG_HEADER + (long) toPush.size() * ENTRY_BYTES;
        BloomSim digestB = null;
        Set<Long> exactB = null;
        if (ae) {
            exactB = new HashSet<>();
            for (Map.Entry<Integer, DhtEntry> e : b.dht.entrySet()) exactB.add(key(e.getKey(), e.getValue()));
            reqBytes += (long) exactB.size() * KEY_BYTES;
        } else {
            digestB = b.build(b.dht, b.nextSalt());
            reqBytes += digestB.wireBytes();
        }
        addBytes(reqBytes);
        entriesCycle += toPush.size();

        // 4. A fusionne D(A) puis calcule D(B)
        for (Map.Entry<Integer, DhtEntry> e : toPush) mergeOne(a.dht, e.getKey(), e.getValue());
        List<Map.Entry<Integer, DhtEntry>> back = new ArrayList<>();
        for (Map.Entry<Integer, DhtEntry> e : a.dht.entrySet()) {
            long k = key(e.getKey(), e.getValue());
            boolean known = ae ? exactB.contains(k) : digestB.mightContain(k);
            if (!known) back.add(e);
        }

        // 5. A -> B : DELTA_RESP { D(B) }
        addBytes(MSG_HEADER + (long) back.size() * ENTRY_BYTES);
        entriesCycle += back.size();
        for (Map.Entry<Integer, DhtEntry> e : back) mergeOne(b.dht, e.getKey(), e.getValue());
    }

    static void addBytes(long b) {
        bytesCycle += b;
        bytesTotal += b;
    }

    // ------------------------------------------------------------------ CRDT LWW

    static void mergeOne(Map<Integer, DhtEntry> target, int id, DhtEntry v) {
        DhtEntry existing = target.get(id);
        if (existing == null || v.timestamp > existing.timestamp) target.put(id, v);
    }

    static void mergeDht(Map<Integer, DhtEntry> target, Map<Integer, DhtEntry> source) {
        for (Map.Entry<Integer, DhtEntry> e : source.entrySet()) mergeOne(target, e.getKey(), e.getValue());
    }

    /** API utilisee par les Initializer / Observer. */
    public void putEntry(int blockId, int hostNodeId, long timestamp) {
        dht.put(blockId, new DhtEntry(hostNodeId, timestamp));
    }

    public int size() {
        return dht.size();
    }
}
