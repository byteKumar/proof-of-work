package dev.bytekumar.dbosobjects.example;

/** Same shape as {@link Account}; see {@link NaiveAccountImpl}. */
public interface NaiveAccount {
  long depositInTwoParts(long amountCents);

  long balance();
}
