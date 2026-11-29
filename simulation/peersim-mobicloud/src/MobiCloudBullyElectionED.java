package mobicloud;

import peersim.config.Configuration;
import peersim.config.FastConfig;
import peersim.core.CommonState;
import peersim.core.Linkable;
import peersim.core.Node;
import peersim.edsim.EDProtocol;
import peersim.edsim.EDSimulator;
import peersim.transport.Transport;

import java.util.HashMap;
import java.util.Map;

/**
 * Version evenementielle de l'election Bully (etape 3 de la revision, R2-7).
 *
 * Le noeud ne lit plus directement l'etat de ses voisins. A chaque tir de son timer
 * (periode 'period' ms, jitter +/- 'jitter', phase aleatoire) :
 *   1. il applique les memes regles que MobiCloudBullyElection, mais sur sa VUE locale :
 *      les reponses (score, statut) recues de ses voisins depuis moins de 'timeout' ms ;
 *   2. il envoie un PING a chacun de ses voisins ; chaque voisin vivant repond PONG
 *      { score, statut } via la couche de transport (latence, pertes).
 * Un voisin dont on n'a plus de nouvelles depuis 'timeout' ms est considere absent :
 * c'est ainsi que la panne d'un super-pair est detectee.
 */
public class MobiCloudBullyElectionED extends MobiCloudBullyElection implements EDProtocol, EDStartable {

    private final int linkPid;
    private final long period;
    private final double jitter;
    private final long timeout;
    private int epoch = 0;
    private boolean warmed = false;
    /** vue locale : id du voisin -> { score, superPeer (0/1), date de la derniere reponse } */
    private Map<Long, double[]> view = new HashMap<>();

    static final class Timer { final int epoch; Timer(int e) { epoch = e; } }
    static final class Ping { final Node from; Ping(Node f) { from = f; } }
    static final class Pong { final long id; final double score; final boolean sp;
        Pong(long i, double s, boolean p) { id = i; score = s; sp = p; } }

    public MobiCloudBullyElectionED(String prefix) {
        super(prefix);
        linkPid = Configuration.getPid(prefix + ".linkable");
        period  = Configuration.getLong(prefix + ".period", 2000);
        jitter  = Configuration.getDouble(prefix + ".jitter", 0.2);
        timeout = Configuration.getLong(prefix + ".timeout", 3 * period);
    }

    @Override
    public Object clone() {
        MobiCloudBullyElectionED c = (MobiCloudBullyElectionED) super.clone();
        c.view = new HashMap<>();
        c.epoch = 0;
        c.warmed = false;
        return c;
    }

    @Override
    public void start(Node node, int pid) {
        epoch++;
        warmed = false;           // apres reconnexion, la vue doit etre reconstruite
        view.clear();
        EDSimulator.add(CommonState.r.nextLong(period), new Timer(epoch), node, pid);
    }

    private void send(Node src, Node dst, Object msg, int pid) {
        ((Transport) src.getProtocol(FastConfig.getTransport(pid))).send(src, dst, msg, pid);
    }

    @Override
    public void processEvent(Node node, int pid, Object ev) {
        if (!node.isUp()) return;
        if (ev instanceof Timer) {
            if (((Timer) ev).epoch != epoch) return;
            double f = 1.0 + jitter * (2 * CommonState.r.nextDouble() - 1);
            EDSimulator.add(Math.max(1, Math.round(period * f)), new Timer(epoch), node, pid);
            if (warmed) evaluate();
            warmed = true;
            Linkable lk = (Linkable) node.getProtocol(linkPid);
            for (int i = 0; i < lk.degree(); i++) {
                Node p = lk.getNeighbor(i);
                if (p != null && p != node) send(node, p, new Ping(node), pid);
            }
        } else if (ev instanceof Ping) {
            send(node, ((Ping) ev).from, new Pong(node.getID(), score, isSuperPeer), pid);
        } else if (ev instanceof Pong) {
            Pong m = (Pong) ev;
            view.put(m.id, new double[] { m.score, m.sp ? 1 : 0, CommonState.getTime() });
        }
    }

    /** Memes regles que MobiCloudBullyElection.nextCycle, appliquees a la vue fraiche. */
    private void evaluate() {
        long now = CommonState.getTime();
        double maxScore = 0.0;
        boolean higherSp = false;
        for (double[] v : view.values()) {
            if (now - (long) v[2] > timeout) continue;
            if (v[0] > maxScore) maxScore = v[0];
            if (v[1] > 0 && v[0] > score) higherSp = true;
        }
        if (higherSp) isSuperPeer = false;
        else if (score >= maxScore) isSuperPeer = true;
    }
}
