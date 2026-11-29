package mobicloud;

import peersim.core.Node;

/** Protocole evenementiel pilote par un timer periodique propre a chaque noeud. */
public interface EDStartable {
    /** (Re)demarre le timer du noeud ; appele a l'init et a chaque reconnexion (churn). */
    void start(Node node, int pid);
}
