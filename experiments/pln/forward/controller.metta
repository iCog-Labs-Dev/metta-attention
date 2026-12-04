(= (Forward.Identity $sentence)
   (py-call (forward_state.identity (Baseline.Canonical $sentence))))

(= (Forward.Focused $sentence)
   (let $id (Forward.Identity $sentence)
      (and (isAtomInAf $id) (> (getSti $id) 0.0))))

(= (Forward.Rank $sentence)
   (if (== $sentence ()) -1.0 (getSti (Forward.Identity $sentence))))

(= (Forward.Pool $tasks $focused)
   (collapse (let $sentence (superpose $tasks)
      (if (== (Forward.Focused $sentence) $focused) $sentence (empty)))))

(= (Forward.AttendedBest $pool)
   (let* (($best (BestCandidate Forward.Rank () $pool))
          ($sti (Forward.Rank $best))
          ($ties (collapse (let $sentence (superpose $pool)
                   (if (== (Forward.Rank $sentence) $sti) $sentence (empty))))))
      (BestCandidate PriorityRank () $ties)))

(= (Forward.Pick $tasks)
   (if (== (Forward.Condition) ecan_guided)
      (let* (($explore (== (py-call (forward_state.explore)) 1))
             ($pool (Forward.Pool $tasks (not $explore))))
         (if (== $pool ())
            ((BestCandidate PriorityRank () $tasks) fallback)
            (if $explore
               ((car-atom $pool) exploration)
               ((Forward.AttendedBest $pool) attention))))
      ((BestCandidate PriorityRank () $tasks) confidence)))

(= (Forward.PickAndRecord $tasks)
   (let* ((($selected $reason) (once (Forward.Pick $tasks)))
          ($_record (py-call (forward_state.selection
                     (Baseline.Canonical $selected) $reason
                     (Forward.Rank $selected) (Forward.Focused $selected)))))
      $selected))

(= (Forward.RecordStep $selected $tasks $beliefs $derived)
   (if (Forward.Detailed)
      (py-call (forward_state.observe
         (Baseline.Canonical ($tasks $beliefs $derived))))
      (py-call (forward_state.observe ()))))

(= (Forward.Steps $state $remaining)
   (let ($tasks $beliefs) $state
      (if (or (<= $remaining 0) (== $tasks ()))
         $state
         (let* (($next (once (PLN.Derive $tasks $beliefs 1 (Forward.TaskLimit) (Forward.BeliefLimit))))
                ($_after (if (Forward.Detailed)
                            (py-call (forward_state.after (Baseline.Canonical $next)))
                            0)))
            (Forward.Steps $next (- $remaining 1))))))

(= (Forward.Loop $state $remaining)
   (let ($tasks $beliefs) $state
      (if (or (<= $remaining 0) (== $tasks ()))
         $state
         (let* (($person (py-call (forward_state.begin_batch)))
                ($ecanTime (once (Forward.UpdateAttention $state $person)))
                ($budget (min $remaining (Forward.BatchSize)))
                ($start (current-time))
                ($next (Forward.Steps $state $budget))
                ($end (current-time))
                ($_record (py-call (forward_state.end_batch $budget $ecanTime (* 1000.0 (- $end $start))))))
            (Forward.Loop $next (- $remaining $budget))))))

(= (Forward.Run $kb)
   (let* (($initial ($kb $kb))
          ($_initial (py-call (forward_state.initial (Baseline.Canonical $initial))))
          ($final (Forward.Loop $initial (Forward.MaxSteps))))
      (py-call (forward_state.finish (Baseline.Canonical $final)))))
