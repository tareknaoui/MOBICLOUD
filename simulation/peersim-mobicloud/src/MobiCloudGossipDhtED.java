package mobicloud;

import peersim.config.Configuration;
import peersim.config.FastConfig;
import peersim.core.CommonState;
import peersim.core.Linkable;
import peersim.core.Node;
import peersim.edsim.EDProtocol;
import peersim.edsim.EDSimulator;
import peersim.transport.Transport;

import java.util.AbstractMap;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Version evenementielle du gossip DHT (etape 3 de la revision, R2-7).
 *
 * Memes modes et meme protocole push-pull que MobiCloudGossipDht, mais :
 *   - chaque noeud a son propre timer : periode 'period' (ms) avec un jitter de +/- 'jitter'
 *     a chaque tir, et une phase initiale aleatoire (pas d'horloge commune) ;
 *   - chaque etape du round est un vrai message envoye par la couche de transport PeerSim
 *     (latence aleatoire, pertes possibles) ; un message perdu termine le round ;
 *   - le destinataire repond avec son etat AU MOMENT de la reception, pas a l'envoi ;
 *   - un message destine a un noeud deconnecte est perdu.
 *
 * Les octets sont comptes a l'envoi (un message perdu a quand meme coute de l'energie).
 */
public class MobiCloudGossipDhtED extends MobiCloudGossipDht implements EDProtocol, EDStartable {

    private final long period;
    private final double jitter;
    private int epoch = 0;

    // ------------------------------------------------------------------ messages
    static final class Timer { final int epoch; Timer(int e) { epoch = e; } }
    static final class FullPush { final Node from; final Map<Integer, DhtEntry> d;
        FullPush(Node f, Map<Integer, DhtEntry> d) { from = f; this.d = d; } }
    static final class FullResp { final Map<Integer, DhtEntry> d; FullResp(Map<Integer, DhtEntry> d) { this.d = d; } }
    static final class BloomMsg { final Node from; final BloomSim f; BloomMsg(Node n, BloomSim f) { from = n; this.f = f; } }
    static final class DeltaReq { final Node from; final List<Map.Entry<Integer, DhtEntry>> d;
        final BloomSim digest; final Set<Long> exact;
        DeltaReq(Node n, List<Map.Entry<Integer, DhtEntry>> d, BloomSim g, Set<Long> x) { from = n; this.d = d; digest = g; exact = x; } }
    static final class DeltaResp { final List<Map.Entry<Integer, DhtEntry>> d;
        DeltaResp(List<Map.Entry<Integer, DhtEntry>> d) { this.d = d; } }

    public MobiCloudGossipDhtED(String prefix) {
        super(prefix);
        period = Configuration.getLong(prefix + ".period", 2000);
        jitter = Configuration.getDouble(prefix + ".jitter", 0.2);
    }

    @Override
    public Object clone() {
        MobiCloudGossipDhtED c = (MobiCloudGossipDhtED) super.clone();
        c.epoch = 0;
        return c;
    }

    @Override
    public void start(Node node, int pid) {
        epoch++;
        EDSimulator.add(CommonState.r.nextLong(period), new Timer(epoch), node, pid);
    }

    private long nextDelay() {
        double f = 1.0 + jitter * (2 * CommonState.r.nextDouble() - 1);
        return Math.max(1, Math.round(period * f));
    }

    private static void send(Node src, Node dst, Object msg, int pid) {
        Transport t = (Transport) src.getProtocol(FastConfig.getTransport(pid));
        t.send(src, dst, msg, pid);
    }

    private static List<Map.Entry<Integer, DhtEntry>> snapshot(List<Map.Entry<Integer, DhtEntry>> l) {
        List<Map.Entry<Integer, DhtEntry>> out = new ArrayList<>(l.size());
        for (Map.Entry<Integer, DhtEntry> e : l) out.add(new AbstractMap.SimpleImmutableEntry<>(e.getKey(), e.getValue()));
        return out;
    }

    @Override
    public void processEvent(Node node, int pid, Object ev) {
        if (!node.isUp()) return;

        if (ev instanceof Timer) {
            if (((Timer) ev).epoch != epoch) return; // timer perime (noeud redemarre)
            EDSimulator.add(nextDelay(), new Timer(epoch), node, pid);
            Linkable lk = (Linkable) node.getProtocol(linkablePid);
            for (int i = 0; i < fanout && i < lk.degree(); i++) {
                Node peer = lk.getNeighbor(CommonState.r.nextInt(lk.degree()));
                if (peer == null || peer == node) continue;
                roundsCycle++;
                if ("full".equals(mode)) {
                    addBytes(MSG_HEADER + (long) dht.size() * ENTRY_BYTES);
                    entriesCycle += dht.size();
                    send(node, peer, new FullPush(node, new HashMap<>(dht)), pid);
                } else {
                    BloomSim f = build(dht, nextSalt());
                    addBytes(MSG_HEADER + f.wireBytes());
                    send(node, peer, new BloomMsg(node, f), pid);
                }
            }

        } else if (ev instanceof FullPush) {
            FullPush m = (FullPush) ev;
            Map<Integer, DhtEntry> mine = new HashMap<>(dht);
            mergeDht(dht, m.d);
            addBytes(MSG_HEADER + (long) mine.size() * ENTRY_BYTES);
            entriesCycle += mine.size();
            send(node, m.from, new FullResp(mine), pid);

        } else if (ev instanceof FullResp) {
            mergeDht(dht, ((FullResp) ev).d);

        } else if (ev instanceof BloomMsg) {          // B recoit BLOOM(A)
            BloomMsg m = (BloomMsg) ev;
            List<Map.Entry<Integer, DhtEntry>> toPush = new ArrayList<>();
            for (Map.Entry<Integer, DhtEntry> e : dht.entrySet()) {
                if (!m.f.mightContain(key(e.getKey(), e.getValue()))) toPush.add(e);
            }
            incomingRounds++;
            boolean ae = "bloom-salt-ae".equals(mode) && incomingRounds % aeEvery == 0;
            if (!ae && toPush.isEmpty() && rebuildLike(m.f, dht).sameBits(m.f)) return;

            long bytes = MSG_HEADER + (long) toPush.size() * ENTRY_BYTES;
            BloomSim digest = null;
            Set<Long> exact = null;
            if (ae) {
                exact = new HashSet<>();
                for (Map.Entry<Integer, DhtEntry> e : dht.entrySet()) exact.add(key(e.getKey(), e.getValue()));
                bytes += (long) exact.size() * KEY_BYTES;
            } else {
                digest = build(dht, nextSalt());
                bytes += digest.wireBytes();
            }
            addBytes(bytes);
            entriesCycle += toPush.size();
            send(node, m.from, new DeltaReq(node, snapshot(toPush), digest, exact), pid);

        } else if (ev instanceof DeltaReq) {          // A recoit D(A) + resume de B
            DeltaReq m = (DeltaReq) ev;
            for (Map.Entry<Integer, DhtEntry> e : m.d) mergeOne(dht, e.getKey(), e.getValue());
            List<Map.Entry<Integer, DhtEntry>> back = new ArrayList<>();
            for (Map.Entry<Integer, DhtEntry> e : dht.entrySet()) {
                long k = key(e.getKey(), e.getValue());
                boolean known = m.exact != null ? m.exact.contains(k) : m.digest.mightContain(k);
                if (!known) back.add(e);
            }
            addBytes(MSG_HEADER + (long) back.size() * ENTRY_BYTES);
            entriesCycle += back.size();
            send(node, m.from, new DeltaResp(snapshot(back)), pid);

        } else if (ev instanceof DeltaResp) {         // B fusionne D(B)
            for (Map.Entry<Integer, DhtEntry> e : ((DeltaResp) ev).d) mergeOne(dht, e.getKey(), e.getValue());
        }
    }
}
