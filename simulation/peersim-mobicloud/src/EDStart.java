package mobicloud;

import peersim.config.Configuration;
import peersim.core.Control;
import peersim.core.Network;

/** Initialiseur : demarre le timer de chaque noeud pour le protocole 'protocol' (phase aleatoire). */
public class EDStart implements Control {
    private final int pid;

    public EDStart(String prefix) {
        pid = Configuration.getPid(prefix + ".protocol");
    }

    @Override
    public boolean execute() {
        for (int i = 0; i < Network.size(); i++) {
            ((EDStartable) Network.get(i).getProtocol(pid)).start(Network.get(i), pid);
        }
        return false;
    }
}
