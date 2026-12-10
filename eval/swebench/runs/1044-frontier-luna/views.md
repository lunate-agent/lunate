# 1044-frontier-luna - views

- view A (all committed rows): Lunate 18/27, mini-swe-agent 16/26
- view B (both arms ran, steps > 0, n = 25): Lunate 16/25, mini-swe-agent 16/25, step ratio 2.76x

```
instance                                    lunate    baseline
astropy__astropy-12907                         R20         .19
astropy__astropy-14365                         .36          .7
astropy__astropy-8707                          R26         R21
django__django-11095                           R28         R11
django__django-11211                           R50         R17
django__django-11477                           .50         .14
django__django-11790                           R31         .13
django__django-12050                           R26          R9
django__django-12308                           .30          .9
django__django-12858                           R20         R14
django__django-13128                           R38         R12
django__django-13363                           R50          R8
django__django-13568                           R38         R14
django__django-13810                           R27          R9
django__django-14034                           .33         .11
django__django-14349                           R16         R11
django__django-14559                           R34         R10
django__django-14792                           .22          .9
django__django-15128                           .50         R11
django__django-15380                           .50         R13
django__django-15572                           R26         R10
django__django-15930                           R29         R14
django__django-16145                           R20         R10
django__django-16502                           .41         .10
django__django-16667                           .19          .7
django__django-17087                           R30          .0
matplotlib__matplotlib-22719                   R20           .-
```

`R` resolved, `.` unresolved, then the step count; `-` is an instance the arm has no row for
(mini-swe-agent never ran `matplotlib__matplotlib-22719`). `django__django-17087`'s baseline `.0` is the
zero-step row the arm recorded without a patch or a spend.
