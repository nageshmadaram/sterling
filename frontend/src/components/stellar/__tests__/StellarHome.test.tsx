import React from 'react';
import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import {StellarHome} from '../StellarHome';

afterEach(cleanup);

describe('Stellar workspace hub composition',()=>{
  it('renders its own hero, directory, and guidance regions without navigation side effects',()=>{
    const view=render(<StellarHome availableCount={2} administration={false}>
      <button type="button">Synthetic workspace choice</button>
    </StellarHome>);
    expect(screen.getByRole('main',{name:'SterlingHQ workspace hub'})).toBeInTheDocument();
    expect(screen.getByRole('heading',{name:'Choose your workspace',level:1})).toBeInTheDocument();
    expect(screen.getByRole('region',{name:'Choose a workspace'})).toContainElement(
      screen.getByRole('button',{name:'Synthetic workspace choice'})
    );
    // Guide step "02" also exists; the count is its own element.
    expect(view.container.querySelector('.stellar-home-count')).toHaveTextContent(/^02$/);
    expect(screen.getByRole('complementary',{name:'Workspace guide'})).toBeInTheDocument();
    expect(screen.queryByText(/Administration is available/)).not.toBeInTheDocument();
  });

  it('does not expose unverified market, execution or media readiness claims',()=>{
    const view=render(<StellarHome availableCount={0} administration={true}>
      <span>Permission-gated workspace list</span>
    </StellarHome>);
    expect(screen.getByText('00')).toBeInTheDocument();
    expect(screen.getByText(/Administration is available through the workspace selector/)).toBeInTheDocument();
    expect(view.container.querySelector('video,audio,iframe')).toBeNull();
    expect(view.container.querySelector('form')).toBeNull();
  });
});
