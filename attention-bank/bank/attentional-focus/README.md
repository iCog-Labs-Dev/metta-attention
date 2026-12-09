# Attentional-focus

## Overview

The attentional-focus module is a module used to define atoms in **attentionalFocus**.

## attentionalFocus

The **attentionalFoucs** (**AF**) is a list whose size is dictatied by the **MAX_AF_SIZE**
located in the [AttentionParam](../../../attention/AttentionParam.metta)

The expresssion is used to store all atoms that are deemed to be important by the value
of the STI. 

`getAfAtoms` returns the current focus membership, up to **MAX_AF_SIZE** atoms.
When the focus is full, an incoming atom with STI greater than the current
minimum replaces one minimum-STI entry. If several entries share that minimum,
the first matching entry is replaced; the other tied entries remain in focus.
An incoming atom with equal STI does not displace an existing entry.

`updateAf` uses a shared mutex so concurrent callers perform the membership
check, replacement, and minimum-STI refresh as one update. This prevents a
caller from selecting an entry using a minimum that another caller has changed.

Leaving the focus does not erase an atom's attention value. Updating an atom
already in the focus changes its recorded STI without adding a duplicate.
The focus is maintained incrementally; it is not a fresh global top-k sort
after every change to an attention value.


## Functions

The functions in the module are used 
 - to get atoms that should be in af
 - get random atom in and not in af
 - get atoms with specific links in af

