!(import! &self (library lib_import))
!(import_prolog_function working_dir)
!(import_prolog_function directory_file_path)
!(import_prolog_function absolute_file_name)

(= (registerLocalMettaAttentionLibrary)
    (let*
        (
            ($testDir (working_dir))
            ($rootPath (directory_file_path $testDir "../../../.."))
            ($repoRoot (absolute_file_name $rootPath))
        )
        (assertaPredicate (Predicate (library_path $repoRoot)))
    )
)

!(registerLocalMettaAttentionLibrary)
!(import! &self (library lib_he))
!(import! &self (library lib_spaces))

!(import! &self (library metta-attention attention/AttentionParam))
!(import! &self (library metta-attention attention-bank/utilities/helper-functions))
!(import! &self (library metta-attention attention-bank/bank/importance-index/importance-index))
!(import! &self (library metta-attention attention-bank/attention-value/getter-and-setter))
!(import! &self (library metta-attention attention-bank/bank/attention-bank))
!(import! &self (library metta-attention attention-bank/bank/attentional-focus/attentional-focus))
!(import! &self (library metta-attention attention-bank/bank/stochastic-importance-diffusion/stochastic-importance-diffusion)); !(import! &self ../../../../../metta-attention/attention-bank/utilities/recentVal)
!(import! &self (library metta-attention attention/Neighbors))
!(import! &self (library metta-attention attention/RentCollectionAgent/RentCollectionBaseAgent/RentCollectionBaseAgent))
!(import! &self (library metta-attention attention/RentCollectionAgent/WARentCollectionAgent/WARentCollectionAgent))
!(import! &self (library metta-attention attention/RentCollectionAgent/AFRentCollectionAgent/AFRentCollectionAgent))




;lower max AFsize for testing
!(updateAttentionParam MAX_AF_SIZE 4.0)

!(test (getAttentionParam MAX_AF_SIZE) 4.0)


!(stimulate b 3000.0)
!(stimulate c 1500.0)
!(stimulate d 290.0)
!(stimulate (Hebbianlink a b) 50.0)
!(stimulate (Hebbianlink (Hebbianlink c d) (Hebbianlink c b)) 5.0)


!(test (getSti b) 60000.0)
!(test (getSti c) 30000.0)
!(test (getSti d) 2900.0)
!(test (getSti (Hebbianlink a b)) 355.0)
!(test (getSti (Hebbianlink (Hebbianlink c d) (Hebbianlink c b))) 33.725)
!(test (selectTargets) (Hebbianlink (Hebbianlink c d) (Hebbianlink c b)))

; !(getSti (Hebbianlink (Hebbianlink c d) (Hebbianlink c b)))

!((let $res (selectTargets) (elapsedTime $res) ))

; !(match &atomBinInfo ($in $val) $val)

!(WARentCollectionAgent-Run)

; Sleep for the computed time to match C++ behavior

; !(py-call (time.sleep 0.5))

; !(WARentCollectionAgent-Run)


!(test (< (getSti (Hebbianlink (Hebbianlink c d) (Hebbianlink c b))) 33.725) True) ;must have lower sti

; !(getSti (Hebbianlink (Hebbianlink c d) (Hebbianlink c b)))

!(test (getSti b) 60000.0)
!(test (getSti c) 30000.0)
!(test (getSti d) 2900.0)
!(test (getSti (Hebbianlink a b)) 355.0)



; Regression coverage for preserving shared rent baselines across WA calls.
; The WA probes use distinct STI values; AF reuses the unseen probe's STI.
(= (setupWABaselineProbes)
    (let*
        (
            ($_waUnseen (setAv wa_unseen_probe (100.0 100.0 0.0)))
            ($_waExisting (setAv wa_existing_probe (200.0 100.0 0.0)))
            ($_afAfterWa (setAv af_after_wa_probe (100.0 100.0 0.0)))
            ($_stiRent (updateAttentionParam StartingAtomStiRent 2.0))
            ($_ltiRent (updateAttentionParam StartingAtomLtiRent 3.0))
            ($_fundSti (updateAttentionParam FUNDS_STI 900.0))
            ($_fundLti (updateAttentionParam FUNDS_LTI 900.0))
            ($_targetSti (updateAttentionParam TARGET_STI 1000.0))
            ($_targetLti (updateAttentionParam TARGET_LTI 1000.0))
            ($_bufferSti (updateAttentionParam STI_FUNDS_BUFFER 1000.0))
            ($_bufferLti (updateAttentionParam LTI_FUNDS_BUFFER 1000.0))
        )
        ()
    )
)

(= (seedExistingWABaselineBin $atom)
    (let*
        (
            ($index (importanceBin (getSti $atom)))
            ($_record (add-atom &atomBinInfo
                ($index ((count 1) (index $index) (_size 1.0)
                         (update_rate 1.0) (last_update -100.0)))))
        )
        ()
    )
)

!(setupWABaselineProbes)

; This probe uses an untouched bin. Verify the record is absent and its
; elapsed lookup is zero; no duration from wall-clock initialization is used.
!(test
    (let $index (importanceBin (getSti wa_unseen_probe))
        (collapse (match &atomBinInfo ($index $_) True)))
    ())
!(test (calcElapsedTime (importanceBin (getSti wa_unseen_probe))) 0.0)
!(collectRent wa_unseen_probe)
!(test (getAttentionParam StartingAtomStiRent) 2.0)
!(test (getAttentionParam StartingAtomLtiRent) 3.0)

; Seed a distinct existing bin with known size/rate. The elapsed-scaled rent
; is therefore deterministic (elapsed = size / rate = 1), without a sleep.
!(seedExistingWABaselineBin wa_existing_probe)
!(collectRent wa_existing_probe)
!(test (approxEqual (getSti wa_existing_probe) 197.8 0.0001) True)
!(test (approxEqual (getLti wa_existing_probe) 96.7 0.0001) True)
!(test (getAttentionParam StartingAtomStiRent) 2.0)
!(test (getAttentionParam StartingAtomLtiRent) 3.0)

; Direct applyRent avoids AF timer scheduling. Reset fund inputs changed by WA
; and verify AF still charges from the original baseline values.
!(updateAttentionParam FUNDS_STI 900.0)
!(updateAttentionParam FUNDS_LTI 900.0)
!(applyRent 1.0 af_after_wa_probe)
!(test (approxEqual (getSti af_after_wa_probe) 97.8 0.0001) True)
!(test (approxEqual (getLti af_after_wa_probe) 96.7 0.0001) True)
!(test (getAttentionParam StartingAtomStiRent) 2.0)
!(test (getAttentionParam StartingAtomLtiRent) 3.0)
