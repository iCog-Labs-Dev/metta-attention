(= (Forward.Start $kb)
   ($kb $kb))

(= (Forward.Batch ($tasks $beliefs) $steps $tasklimit $belieflimit)
   (PLN.Derive $tasks $beliefs $steps $tasklimit $belieflimit))

(= (Forward.Batches $state $budgets $tasklimit $belieflimit)
   (if (== $budgets ())
      $state
      (let $next (Forward.Batch $state (car-atom $budgets) $tasklimit $belieflimit)
         (Forward.Batches $next (cdr-atom $budgets) $tasklimit $belieflimit))))
