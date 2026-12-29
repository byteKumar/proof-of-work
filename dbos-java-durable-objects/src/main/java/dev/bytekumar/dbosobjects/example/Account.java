package dev.bytekumar.dbosobjects.example;

/** An account entity: the "payment is a workflow, the account is an object" example. */
public interface Account {
  /** Deposit twice with a side effect after each half, to show recovery mid-method. */
  long depositInTwoParts(long amountCents);

  long balance();
}
