package mobicloud;

import peersim.config.Configuration;
import peersim.core.CommonState;
import peersim.core.Control;
import peersim.core.Network;
import peersim.core.Node;

/**
 * Observateur du gossip avec filtre de Bloom (etape 2 de la revision).
 * CSV : cycle ; avg_dht ; converged ; alive ; missing ; bytes_cycle ; entries_cycle ;
 *       rounds_cycle ; bytes_total
 *   missing      = somme sur les noeuds vivants des entrees manquantes, par rapport a l'union
 *                  des entrees detenues par les noeuds vivants (= ce qui est atteignable)
 *   converged    = noeuds vivants qui detiennent toute cette union
 *   bytes_cycle  = octets echanges pendant le cycle (tous messages)
 *   entries_cycle= entrees DHT transferees pendant le cycle
 */
public class GossipObserver implements Control {

    private final int dhtPid;
    private final int targetSize;
    /** duree d'un cycle dans l'unite du simulateur (1 en mode cycles, 2000 ms en ED). */
    private final long unit;

    public GossipObserver(String prefix) {
        dhtPid = Configuration.getPid(prefix + ".protocol");
        targetSize = Configuration.getInt(prefix + ".targetSize", 100);
        unit = Configuration.getLong(prefix + ".timeUnit", 1);
    }

    @Override
    public boolean execute() {
        long total = 0, missing = 0;
        int converged = 0, alive = 0;
        java.util.HashSet<Integer> union = new java.util.HashSet<>();
        for (int i = 0; i < Network.size(); i++) {
            Node n = Network.get(i);
            if (n.isUp()) union.addAll(((MobiCloudGossipDht) n.getProtocol(dhtPid)).dht.keySet());
        }
        int target = Math.min(targetSize, union.size());
        for (int i = 0; i < Network.size(); i++) {
            Node n = Network.get(i);
            if (!n.isUp()) continue;
            alive++;
            int s = ((MobiCloudGossipDht) n.getProtocol(dhtPid)).size();
            total += s;
            missing += Math.max(0, target - s);
            if (s >= target) converged++;
        }
        double avg = alive > 0 ? (double) total / alive : 0;
        System.out.println((CommonState.getTime() / unit) + ";" + String.format(java.util.Locale.ROOT, "%.2f", avg)
            + ";" + converged + ";" + alive + ";" + missing + ";" + MobiCloudGossipDht.bytesCycle
            + ";" + MobiCloudGossipDht.entriesCycle + ";" + MobiCloudGossipDht.roundsCycle
            + ";" + MobiCloudGossipDht.bytesTotal);
        MobiCloudGossipDht.bytesCycle = 0;
        MobiCloudGossipDht.entriesCycle = 0;
        MobiCloudGossipDht.roundsCycle = 0;
        return false;
    }
}
