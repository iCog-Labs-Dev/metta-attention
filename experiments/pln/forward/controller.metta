(= (forwardIdentity $sentence)
   (py-call (forward_state.identity (canonicalSnapshot $sentence))))

(= (forwardFocused $sentence)
   (let $id (forwardIdentity $sentence)
      (and (isAtomInAf $id) (> (getSti $id) 0.0))))

(= (forwardRank $sentence)
   (if (== $sentence ()) -1.0 (getSti (forwardIdentity $sentence))))

(= (forwardPool $tasks $focused)
   (collapse (let $sentence (superpose $tasks)
      (if (== (forwardFocused $sentence) $focused) $sentence (empty)))))

(= (forwardAttendedBest $pool)
   (let* (($best (BestCandidate forwardRank () $pool))
          ($sti (forwardRank $best))
          ($ties (collapse (let $sentence (superpose $pool)
                   (if (== (forwardRank $sentence) $sti) $sentence (empty))))))
      (BestCandidate PriorityRank () $ties)))

(= (forwardPick $tasks)
   (if (== (forwardCondition) ecan_guided)
      (let* (($explore (== (py-call (forward_state.explore)) 1))
             ($pool (forwardPool $tasks (not $explore))))
         (if (== $pool ())
            ((BestCandidate PriorityRank () $tasks) fallback)
            (if $explore
               ((car-atom $pool) exploration)
               ((forwardAttendedBest $pool) attention))))
      ((BestCandidate PriorityRank () $tasks) confidence)))

(= (forwardPickAndRecord $tasks)
   (let* ((($selected $reason) (once (forwardPick $tasks)))
          ($_record (py-call (forward_state.selection
                     (canonicalSnapshot $selected) $reason
                     (forwardRank $selected) (forwardFocused $selected)))))
      $selected))

(= (forwardRecordStep $selected $tasks $beliefs $derived)
   (if (forwardDetailed)
      (py-call (forward_state.observe
         (canonicalSnapshot ($tasks $beliefs $derived))))
      (py-call (forward_state.observe ()))))

(= (forwardSteps $state $remaining)
   (let ($tasks $beliefs) $state
      (if (or (<= $remaining 0) (== $tasks ()))
         $state
         (let* (($next (once (PLN.Derive $tasks $beliefs 1 (forwardTaskLimit) (forwardBeliefLimit))))
                ($_after (if (forwardDetailed)
                            (py-call (forward_state.after (canonicalSnapshot $next)))
                            0)))
            (forwardSteps $next (- $remaining 1))))))

(= (forwardLoop $state $remaining)
   (let ($tasks $beliefs) $state
      (if (or (<= $remaining 0) (== $tasks ()))
         $state
         (let* (($members (py-call (forward_state.begin_batch)))
                ($ecanTime (once (forwardUpdateAttention $state $members)))
                ($budget (min $remaining (forwardBatchSize)))
                ($start (current-time))
                ($next (forwardSteps $state $budget))
                ($end (current-time))
                ($_record (py-call (forward_state.end_batch $budget $ecanTime (* 1000.0 (- $end $start))))))
            (forwardLoop $next (- $remaining $budget))))))

(= (forwardRun $kb)
   (let* (($initial ($kb $kb))
          ($_initial (py-call (forward_state.initial (canonicalSnapshot $initial))))
          ($final (forwardLoop $initial (forwardMaxSteps))))
      (py-call (forward_state.finish (canonicalSnapshot $final)))))
