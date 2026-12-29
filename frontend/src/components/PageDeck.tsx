import { useEffect, useState, type CSSProperties } from "react";

import { useReducedMotion } from "../useMedia";

const CARDS = 5;
const TIME = { scan: 3400, leave: 850 };

/** The width of each line in percent, 0 for a gap between paragraphs. Each card marks other rows. */
const LINES = [97, 100, 94, 99, 58, 0, 96, 100, 93, 98, 71];
const MARKED = [[2, 3], [7, 8], [1], [3, 9], [6]];

/** Pages passing under a scanning light. Only a picture: the real progress is in the list beside it. */
export function PageDeck({ pages }: { pages: number }) {
  const [turn, setTurn] = useState(0); // how many pages have left; card `turn % CARDS` is in front
  const [leaving, setLeaving] = useState(false);
  const still = useReducedMotion();

  useEffect(() => {
    if (still) return;
    const timer = window.setTimeout(
      () => {
        if (leaving) setTurn(turn + 1);
        setLeaving(!leaving);
      },
      leaving ? TIME.leave : TIME.scan,
    );
    return () => window.clearTimeout(timer);
  }, [still, leaving, turn]);

  return (
    <div className="deck" aria-hidden>
      {MARKED.map((marked, card) => {
        const slot = (card - (turn % CARDS) + CARDS) % CARDS;
        const front = slot === 0;
        const place = leaving ? (front ? "deck-leaves" : `deck-${slot - 1}`) : `deck-${slot}`;
        return (
          <div key={card} className={`deck-page ${place}`}>
            <div className="deck-line deck-heading" />
            {LINES.map((width, row) => (
              <div
                key={row}
                className={`deck-line${marked.includes(row) ? " deck-marked" : ""}`}
                style={{ width: `${width}%`, "--row": row } as CSSProperties}
              />
            ))}
            <p className="deck-number">{pages > 0 ? ((turn + slot) % pages) + 1 : ""}</p>
            {front && !leaving && !still && <div className="deck-beam" />}
          </div>
        );
      })}
    </div>
  );
}
