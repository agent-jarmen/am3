import type { CSSProperties, ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
  glow?: boolean;
  style?: CSSProperties;
}

export function Card({ children, className = "", glow = false, style }: CardProps) {
  return (
    <div className={`card ${glow ? "card-glow" : ""} ${className}`} style={style}>
      {children}
    </div>
  );
}

interface CardHeaderProps {
  title: string;
  icon?: ReactNode;
  action?: ReactNode;
}

export function CardHeader({ title, icon, action }: CardHeaderProps) {
  return (
    <div className="card-header">
      <h2>
        {icon ? <span className="icon">{icon}</span> : null}
        {title}
      </h2>
      {action ? <div>{action}</div> : null}
    </div>
  );
}
