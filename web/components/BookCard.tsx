import type { CSSProperties } from "react";
import type { Book } from "../lib/api";
import { type Binding, SIGNALS, coverLines, flagHeight, redFlags, signalWord, titleSize } from "../lib/signals";

type Props = {
  book: Book;
  binding: Binding;
  index: number;
  onWhereClick: () => void;
};

type Vars = CSSProperties & Record<`--${string}`, string | number>;

function Flags({ book }: { book: Book }) {
  const profile = book.profile;
  if (!profile) return null;
  const warning = redFlags(profile).length > 0;

  return (
    <div className="flags" aria-hidden="true">
      {SIGNALS.map(({ key }, flag) => (
        <span key={key} className="flag" style={{ "--h": `${flagHeight(profile[key])}px`, "--f": flag } as Vars} />
      ))}
      {warning && <span className="flag flag-red" style={{ "--f": SIGNALS.length } as Vars} />}
    </div>
  );
}

function Cover({ book, binding }: { book: Book; binding: Binding }) {
  const { paths, stroke } = coverLines(book);

  return (
    <div className="cover" style={{ "--bg": binding.bg, "--fg": binding.fg } as Vars}>
      <h3 id={`book-${book.id}`} className={`cover-title size-${titleSize(book.title)}`}>{book.title}</h3>
      <p className="cover-author">{book.author}</p>
      <svg className="cover-art" viewBox="0 0 100 60" preserveAspectRatio="none" aria-hidden="true">
        {paths.map((path, line) => (
          <path key={line} d={path} fill="none" stroke="currentColor" strokeWidth={stroke}
            strokeLinejoin="miter" vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
    </div>
  );
}

function Signals({ book }: { book: Book }) {
  const profile = book.profile;
  if (!profile) return null;
  const reasons = redFlags(profile);

  return (
    <dl className="signals">
      {SIGNALS.map(({ key, label, words }) => (
        <div key={key} className="signal">
          <span className="signal-flag" style={{ "--h": `${flagHeight(profile[key]) / 4}px` } as Vars} aria-hidden="true" />
          <dt>{label}</dt>
          <dd>{signalWord(words, profile[key])}</dd>
        </div>
      ))}
      {reasons.length > 0 && (
        <div className="signal signal-red">
          <span className="signal-flag" aria-hidden="true" />
          <dt>Осторожно</dt>
          <dd>{reasons.join(", ")}</dd>
        </div>
      )}
    </dl>
  );
}

export function BookCard({ book, binding, index, onWhereClick }: Props) {
  return (
    <article className="book" style={{ "--i": index } as Vars} aria-labelledby={`book-${book.id}`}>
      <div className="book-head">
        <div className="stand">
          <div className="cover-wrap">
            <Flags book={book} />
            <Cover book={book} binding={binding} />
          </div>
        </div>
        <Signals book={book} />
      </div>
      <div className="book-body">
        <p className="why"><strong>Почему подойдёт.</strong> {book.why}</p>
        <p className="summary">{book.summary}</p>
        <div className="where">
          <p className="where-label">Где взять</p>
          <ul>
            {book.where.map((place) => (
              <li key={place.url}>
                <a className="button secondary small" href={place.url} target="_blank" rel="noopener noreferrer" onClick={onWhereClick}>
                  {place.name}
                  <span className="sr-only"> (откроется в новой вкладке)</span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </article>
  );
}
