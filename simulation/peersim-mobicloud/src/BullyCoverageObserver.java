package mobicloud;

import peersim.config.Configuration;
import peersim.core.CommonState;
import peersim.core.Control;
import peersim.core.Linkable;
import peersim.core.Network;
import peersim.core.Node;

/**
 * Observateur d'election (etape 3), valable en mode cycles et en mode evenementiel.
 * CSV : cycle ; superpeers ; covered ; alive ; orphans
 *   superpeers = noeuds VIVANTS qui se declarent super-pair
 *   covered    = noeuds vivants qui sont super-pair ou ont un voisin vivant super-pair
 *   orphans    = alive - covered (noeuds sans super-pair joignable : trou d'election)
 * 'timeUnit' : duree d'un cycle dans l'unite du simulateur (1 en mode cycles, 2000 ms en ED).
 */
public class BullyCoverageObserver implements Control {
    private final int pid, linkPid;
    private final long unit;

    public BullyCoverageObserver(String prefix) {
        pid = Configuration.getPid(prefix + ".protocol");
        linkPid = Configuration.getPid(prefix + ".linkable");
        unit = Configuration.getLong(prefix + ".timeUnit", 1);
    }

    @Override
    public boolean execute() {
        int sp = 0, covered = 0, alive = 0;
        for (int i = 0; i < Network.size(); i++) {
            Node n = Network.get(i);
            if (!n.isUp()) continue;
            alive++;
            MobiCloudBullyElection b = (MobiCloudBullyElection) n.getProtocol(pid);
            boolean ok = b.isSuperPeer;
            if (b.isSuperPeer) sp++;
            Linkable lk = (Linkable) n.getProtocol(linkPid);
            for (int j = 0; !ok && j < lk.degree(); j++) {
                Node p = lk.getNeighbor(j);
                if (p.isUp() && ((MobiCloudBullyElection) p.getProtocol(pid)).isSuperPeer) ok = true;
            }
            if (ok) covered++;
        }
        System.out.println((CommonState.getTime() / unit) + ";" + sp + ";" + covered + ";" + alive + ";" + (alive - covered));
        return false;
    }
}
