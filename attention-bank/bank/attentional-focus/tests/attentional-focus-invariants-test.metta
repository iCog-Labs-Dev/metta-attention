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
!(import! &self (library metta-attention experiments/logger))
!(import! &self (library metta-attention attention-bank/bank/importance-index/importance-index))
!(import! &self (library metta-attention attention-bank/attention-value/getter-and-setter))
!(import! &self (library metta-attention attention-bank/utilities/helper-functions))
!(import! &self (library metta-attention attention-bank/bank/attention-bank))
!(import! &self (library metta-attention attention-bank/bank/attentional-focus/attentional-focus))
!(import! &self (library metta-attention attention-bank/utilities/recentVal))
!(import! &self (library metta-attention experiments/utils/logger.py))

; Start with a small, known capacity and minimum sentinel.
!(updateAttentionParam MAX_AF_SIZE 2)
!(updateAttentionParam MIN_AF_STI 100000)

; Insert A below capacity.
!(setAv A (10 0 0))
!(test (isAtomInAf A) True)
!(test (size-atom (getAfAtoms)) 1)
!(test (getAllMinSTI (getAfAtoms)) 10)
!(test (getAttentionParam MIN_AF_STI) 10)

; Fill the remaining slot.
!(setAv B (20 0 0))
!(test (isAtomInAf B) True)
!(test (size-atom (getAfAtoms)) 2)
!(test (getAllMinSTI (getAfAtoms)) 10)
!(test (getAttentionParam MIN_AF_STI) 10)

; Update an existing member while AF is full.
!(setAv A (30 0 0))
!(test (isAtomInAf A) True)
!(test (getSti A) 30)
!(test (size-atom (getAfAtoms)) 2)
!(test (getAllMinSTI (getAfAtoms)) 20)
!(test (getAttentionParam MIN_AF_STI) 20)

; A weaker outside candidate should not enter a full AF.
!(setAv C (5 0 0))
!(test (isAtomInAf C) False)
!(test (size-atom (getAfAtoms)) 2)
!(test (getAllMinSTI (getAfAtoms)) 20)
!(test (getAttentionParam MIN_AF_STI) 20)

; A stronger candidate replaces the unique minimum, B.
!(setAv D (40 0 0))
!(test (isAtomInAf D) True)
!(test (isAtomInAf B) False)
!(test (size-atom (getAfAtoms)) 2)
!(test (getAllMinSTI (getAfAtoms)) 30)
!(test (getAttentionParam MIN_AF_STI) 30)

; Decrease A's STI; check the STI and cache consistency without
; asserting whether AF membership should be rebalanced.
!(setAv A (5 0 0))
!(test (getSti A) 5)
!(test (getAttentionParam MIN_AF_STI) (getAllMinSTI (getAfAtoms)))
